import { webcrypto } from "node:crypto";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { loadLiveWorkspace, prepareSelection, saveSelection } from "./liveAnalysis";
import { fixtureSources, scenarioPayload, selectionBlocker, type ResultEnvelope } from "./workspace";

beforeEach(() => vi.stubGlobal("crypto", webcrypto));
afterEach(() => vi.unstubAllGlobals());

function transport(baseline: "PASS" | "BLOCKED") {
  const envelope = scenarioPayload("review") as ResultEnvelope;
  envelope.data.mode = "INTERCHANGE";
  const [first, ...rest] = envelope.data.records.filter(
    (record) => !["IssueSelection", "ContextPackage", "PatchCandidate", "ValidationResult"]
      .includes(record.kind),
  );
  if (!first) throw new Error('Missing test records.');
  envelope.data.records = [first, ...rest];
  const calls: RequestInit[] = [];
  const request = vi.fn(async (rawUrl: string, options?: RequestInit) => {
    const url = decodeURIComponent(rawUrl);
    if (url.endsWith("/findings")) {
      return Response.json(envelope, { headers: {
        "X-Genesis-Baseline": baseline, "X-Genesis-Actor": "actor:owner",
      } });
    }
    if (url.includes("/files/")) {
      const source = fixtureSources.get(url.split("/files/")[1]);
      return new Response(source, { status: source === undefined ? 404 : 200 });
    }
    if (url.endsWith("/issue-selections") && options) {
      calls.push(options);
      if (calls.length === 1) return new Response(null, { status: 503 });
      const proposed = JSON.parse(options.body as string);
      return Response.json({
        ...envelope,
        data: { ...envelope.data, records: [...envelope.data.records, {
          ...proposed, id: "selection:server", approval_ref: "approval:server",
        }] },
      });
    }
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", request);
  return { analysisId: envelope.data.scope.analysis_id, calls, request };
}

it("loads both source ranges without a bearer and retries the same approval proposal", async () => {
  const { analysisId, calls, request } = transport("PASS");
  const workspace = await loadLiveWorkspace(analysisId, new AbortController().signal);
  const duplicate = workspace.findings.find((finding) => finding.category === "DUPLICATION")!;
  expect(selectionBlocker(duplicate, workspace)).toBeNull();
  expect(duplicate.location_ids.map((id) => workspace.views.get(id)?.source))
    .toEqual([fixtureSources.get("file:main"), fixtureSources.get("file:helper")]);
  const prepared = await prepareSelection(workspace, [duplicate]);
  await expect(saveSelection(prepared)).rejects.toThrow("ANALYSIS_REQUEST_FAILED");
  await expect(saveSelection(prepared)).resolves.toMatchObject({
    id: "selection:server", approval_ref: "approval:server",
  });
  expect(calls[0]).toEqual(calls[1]);
  for (const [, options] of request.mock.calls) {
    expect(new Headers(options?.headers).has("Authorization")).toBe(false);
  }
});

it("honors a server-blocked baseline even when the envelope has passing test metadata", async () => {
  const { analysisId } = transport("BLOCKED");
  const workspace = await loadLiveWorkspace(analysisId, new AbortController().signal);
  const finding = workspace.findings.find((candidate) => candidate.eligibility === "ELIGIBLE")!;
  expect(selectionBlocker(finding, workspace)).toMatch(/passing baseline/);
  await expect(prepareSelection(workspace, [finding])).rejects.toThrow("SELECTION_UNAVAILABLE");
});
