import {
  FixtureError,
  readResult,
  buildWorkspace,
  type Finding,
  type IssueSelection,
  type Workspace,
} from "./workspace";

const analysisPattern = /^analysis:[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const actorPattern = /^actor:[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
export const explorerHeaders = { "X-Genesis-Explorer": "1" };

export class LiveAnalysisError extends Error {
  constructor(public code: string) {
    super(code);
  }
}

export function analysisPath(id: string) {
  if (!analysisPattern.test(id)) throw new LiveAnalysisError("INVALID_ANALYSIS_ID");
  return "/api/analyses/" + encodeURIComponent(id);
}

async function result(response: Response) {
  if (response.status === 401) throw new LiveAnalysisError("SESSION_REQUIRED");
  if (response.status === 404) throw new LiveAnalysisError("ANALYSIS_UNAVAILABLE");
  if (response.status === 409) throw new LiveAnalysisError("STALE_SELECTION");
  if (!response.ok) throw new LiveAnalysisError("ANALYSIS_REQUEST_FAILED");
  return readResult(await response.json(), "INTERCHANGE");
}

export async function exchangeExplorerGrant(grant: string) {
  const response = await fetch("/api/security/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify({ grant }),
  });
  if (!response.ok) throw new LiveAnalysisError("SESSION_REQUIRED");
}

export async function loadLiveWorkspace(id: string, signal: AbortSignal): Promise<Workspace> {
  const path = analysisPath(id);
  const response = await fetch(path + "/findings", {
    headers: explorerHeaders, credentials: "same-origin", signal,
  });
  const payload = await result(response);
  const actor = response.headers.get("X-Genesis-Actor") ?? "";
  const baseline = response.headers.get("X-Genesis-Baseline");
  if (
    payload.data.scope.analysis_id !== id || !actorPattern.test(actor)
    || (baseline !== "PASS" && baseline !== "BLOCKED")
  ) throw new FixtureError("INVALID_CONTRACT");

  const locationIds = new Set(payload.data.records.flatMap((record) =>
    record.kind === "Finding" && record.classification === "QUALITY_REFACTOR"
      ? record.location_ids : [],
  ));
  const fileIds = new Set(payload.data.records.flatMap((record) =>
    record.kind === "SourceLocation" && record.resolution === "RESOLVED"
    && record.file_id && locationIds.has(record.id) ? [record.file_id] : [],
  ));
  const sources = new Map<string, string>();
  // Limit concurrent source downloads while keeping both CPD ranges available.
  const pending = [...fileIds];
  await Promise.all(Array.from({ length: Math.min(pending.length, 4) }, async () => {
    for (let id = pending.shift(); id !== undefined; id = pending.shift()) {
      try {
        const file = await fetch(path + "/files/" + encodeURIComponent(id), {
          headers: explorerHeaders, credentials: "same-origin", signal,
        });
        if (file.status === 401) throw new LiveAnalysisError("SESSION_REQUIRED");
        if (file.ok) sources.set(id, new TextDecoder("utf-8", {
          fatal: true, ignoreBOM: true,
        }).decode(await file.arrayBuffer()));
      } catch (error) {
        if (signal.aborted || error instanceof LiveAnalysisError) throw error;
        // The explorer presents the unresolved source state for unavailable bytes.
      }
    }
  }));
  const workspace = await buildWorkspace(payload, sources, "INTERCHANGE");
  const saved = payload.data.records.find((record) => record.kind === "IssueSelection");
  if (saved && saved.actor_id !== actor) throw new FixtureError("INVALID_CONTRACT");
  return {
    ...workspace,
    baselineReady: baseline === "PASS" && workspace.baselineReady,
    live: { actor, saved: saved ?? null },
  };
}

function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return "[" + value.map(canonicalJson).join(",") + "]";
  if (value !== null && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return "{" + Object.keys(record).sort().map((key) =>
      JSON.stringify(key) + ":" + canonicalJson(record[key]),
    ).join(",") + "}";
  }
  return JSON.stringify(value);
}

async function fingerprint(value: unknown) {
  const bytes = new TextEncoder().encode(canonicalJson(value));
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function prepareSelection(workspace: Workspace, findings: Finding[]) {
  if (!workspace.live || !workspace.baselineReady || !findings.length)
    throw new LiveAnalysisError("SELECTION_UNAVAILABLE");
  const ordered = [...findings].sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  const [first, ...remaining] = ordered;
  const [testId, ...otherTests] = workspace.passingTestIds;
  if (!first || !testId) throw new LiveAnalysisError("SELECTION_UNAVAILABLE");
  const snapshot = async (finding: Finding) => ({
    finding_id: finding.id, fingerprint: await fingerprint(finding),
  });
  const snapshots: IssueSelection["snapshots"] = [
    await snapshot(first), ...await Promise.all(remaining.map(snapshot)),
  ];
  const scope = workspace.bundle.scope;
  const key = crypto.randomUUID();
  const now = new Date().toISOString();
  const draft: IssueSelection = {
    schema_version: "1.0.0",
    kind: "IssueSelection",
    id: "selection:" + key,
    scope,
    subject_sha256: scope.baseline_sha256,
    recorded_at: now,
    selected_finding_ids: [first.id, ...remaining.map((finding) => finding.id)],
    baseline_test_result_ids: [testId, ...otherTests],
    snapshots,
    fingerprint: await fingerprint({ scope, snapshots }),
    actor_id: workspace.live.actor,
    created_at: now,
    approval_ref: "approval:" + key,
    eligibility: "ELIGIBLE",
    reasons: [],
  };
  return { key, draft };
}

export async function saveSelection({ key, draft }: Awaited<ReturnType<typeof prepareSelection>>) {
  const response = await fetch(analysisPath(draft.scope.analysis_id) + "/issue-selections", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Idempotency-Key": key },
    credentials: "same-origin",
    body: JSON.stringify(draft),
  });
  const payload = await result(response);
  const saved = payload.data.records.find((record) => record.kind === "IssueSelection");
  if (
    !saved || saved.actor_id !== draft.actor_id || saved.fingerprint !== draft.fingerprint
    || payload.data.scope.analysis_id !== draft.scope.analysis_id
  ) throw new FixtureError("INVALID_CONTRACT");
  return saved;
}
