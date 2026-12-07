import type {
  Attempt, Evidence, Metric, PatchCandidate, TestResult, ValidationResult,
} from "./contracts/types";
import { parsePatchDiff, type DiffFile } from "./patchDiff";
import { fileHash, FixtureError, readResult, sameScope, type Bundle, type Finding } from "./workspace";

type Scope = Bundle["scope"];

interface ReviewJob {
  id: string;
  attemptId: string;
  status: "APPLICABLE" | "REJECTED" | "UNVERIFIED" | "EXHAUSTED";
  allowedCandidateId: string | null;
}

// In-process view input from the fixture. The scope, active attempt and
// allowlist are supplied by the caller independently of the candidates.
export interface ApprovalSnapshot {
  id: string;
  scope: Scope;
  state: "AWAITING_PATCH_APPROVAL" | "COMBINED_VALIDATION";
  jobs: readonly ReviewJob[];
}

export interface CandidateReview {
  candidate: PatchCandidate;
  finding: Finding | undefined;
  attempts: Attempt[];
  validations: ValidationResult[];
  tests: TestResult[];
  evidence: Evidence[];
  files: DiffFile[] | null;
  status: "VERIFIED" | "FAILED" | "UNVERIFIED" | "EXHAUSTED";
  blocker: string | null;
}

export interface PatchReviewData {
  snapshot: ApprovalSnapshot;
  candidates: CandidateReview[];
}

export async function buildPatchReview(
  payload: unknown, snapshot: ApprovalSnapshot, diffArtifacts: ReadonlyMap<string, string>,
): Promise<PatchReviewData> {
  const bundle = readResult(payload, "FIXTURE").data;
  const entities = [...bundle.records, ...bundle.attempts, ...bundle.artifacts, ...bundle.files, ...bundle.test_suites];
  if (new Set(entities.map(({ id }) => id)).size !== entities.length
      || new Set(snapshot.jobs.map(({ id }) => id)).size !== snapshot.jobs.length)
    throw new FixtureError("INVALID_CONTRACT");

  const currentRecords = new Map(bundle.records.filter((record) =>
    sameScope(record.scope, bundle.scope)).map((record) => [record.id, record]));
  const artifacts = new Map(bundle.artifacts.map((artifact) => [artifact.id, artifact]));
  const filesById = new Map(bundle.files.map((file) => [file.id, file]));
  const suites = new Map(bundle.test_suites.map((suite) => [suite.id, suite]));
  const jobs = new Map(snapshot.jobs.map((job) => [job.id, job]));

  function evidenceFor(ids: readonly string[]) {
    return [...new Set(ids)].flatMap((id) => {
      const item = currentRecords.get(id);
      return item?.kind === "Evidence" ? [item] : [];
    });
  }

  function verifiedEvidence(ids: readonly string[], subject: string, deterministic = false) {
    return evidenceFor(ids).some((item) =>
      item.subject_sha256 === subject && item.verification === "VERIFIED"
      && (deterministic ? item.producer_kind === "DETERMINISTIC_TOOL" : item.producer_kind !== "LLM")
      && (item.redaction === "MASKED" || item.redaction === "NO_SENSITIVE_CONTENT")
      && artifacts.get(item.artifact_id)?.redaction === item.redaction);
  }

  function passingTest(test: TestResult, subject: string) {
    const suite = suites.get(test.suite_id);
    return test.subject_sha256 === subject && test.execution_status === "COMPLETED"
      && test.outcome === "PASSED" && test.total !== null && test.total > 0
      && test.passed === test.total && test.failed === 0 && test.skipped === 0
      && test.environment_sha256 !== null && suite?.sha256 === test.suite_sha256
      && suite.case_ids.length === test.total && verifiedEvidence(test.evidence_ids, subject);
  }

  function improvement(metrics: Metric[], subject: string) {
    const baseline = metrics.filter((metric) => metric.phase === "BASELINE");
    const candidate = metrics.filter((metric) => metric.phase === "CANDIDATE");
    if (!baseline.length || metrics.length !== baseline.length + candidate.length
        || baseline.length !== candidate.length) return false;

    const byComparison = (metric: Metric) =>
      JSON.stringify([metric.name, metric.unit, metric.currency_code, metric.direction, metric.comparison_key]);
    const index = new Map(baseline.map((metric) => [byComparison(metric), metric]));
    if (index.size !== baseline.length || new Set(candidate.map(byComparison)).size !== candidate.length)
      return false;

    const deltas = candidate.map((metric) => {
      const before = index.get(byComparison(metric));
      if (!before || before.subject_sha256 !== bundle.scope.baseline_sha256 || metric.subject_sha256 !== subject
          || metric.direction === "CONTEXTUAL" || before.value === null || metric.value === null
          || ![before, metric].every((item) => item.measurement === "MEASURED"
            && item.comparison.tool.version !== null && item.comparison.tool.config_sha256 !== null
            && item.comparison.rule_set_version !== null && item.comparison.environment_sha256 !== null
            && item.comparison.test_suite_state !== "UNKNOWN" && verifiedEvidence(item.evidence_ids, item.subject_sha256)))
        return Number.NaN;
      return (metric.value - before.value) * (metric.direction === "HIGHER_IS_BETTER" ? 1 : -1);
    });
    return deltas.every((delta) => delta >= 0) && deltas.some((delta) => delta > 0);
  }

  async function review(candidate: PatchCandidate): Promise<CandidateReview> {
    const target = currentRecords.get(candidate.target_finding_id);
    const finding = target?.kind === "Finding" ? target : undefined;
    const selection = currentRecords.get(candidate.selection_id);
    const job = jobs.get(candidate.job_id);
    const attempts = bundle.attempts.filter((item) => item.job_id === candidate.job_id)
      .sort((left, right) => left.number - right.number);
    const attempt = attempts.find((item) => item.id === candidate.attempt_id);
    const validations = candidate.validation_ids.flatMap((id) => {
      const record = currentRecords.get(id);
      return record?.kind === "ValidationResult" && record.validation_scope === "CANDIDATE"
        && record.candidate_ids.length === 1 && record.candidate_ids[0] === candidate.id ? [record] : [];
    });
    const testsFor = (validation: ValidationResult) => validation.test_result_ids.flatMap((id) => {
      const record = currentRecords.get(id);
      return record?.kind === "TestResult" ? [record] : [];
    });
    const tests = [...new Map(validations.flatMap(testsFor).map((test) => [test.id, test])).values()];
    const evidence = evidenceFor([
      ...(finding?.evidence_ids ?? []),
      ...attempts.flatMap((item) => item.evidence_ids),
      ...validations.flatMap((item) => [...item.evidence_ids, ...item.security_evidence_ids]),
      ...tests.flatMap((item) => item.evidence_ids),
    ]);
    const scopeMatches = sameScope(snapshot.scope, bundle.scope) && currentRecords.get(candidate.id) === candidate
      && candidate.subject_sha256 === bundle.scope.baseline_sha256;
    const diff = scopeMatches ? diffArtifacts.get(candidate.diff_artifact_id) : undefined;
    const artifact = artifacts.get(candidate.diff_artifact_id);
    const files = diff !== undefined && artifact?.media_type === "text/x-diff"
      && artifact.sha256 === candidate.diff_sha256 && await fileHash(diff) === candidate.diff_sha256
      ? parsePatchDiff(diff, candidate.changed_files) : null;
    const result = { candidate, finding, attempts, validations, tests, evidence, files };
    const verdict = (status: CandidateReview["status"], blocker: string | null) =>
      ({ ...result, status, blocker });

    if (job?.status === "EXHAUSTED") return verdict("EXHAUSTED", "The correction budget is exhausted.");
    if (candidate.applicability === "REJECTED" || candidate.behavior_status === "FAILED"
        || attempt?.execution_status === "FAILED" || (job?.status === "REJECTED" && job.attemptId === attempt?.id)
        || validations.some((item) => item.behavior_status === "FAILED" || item.build_status === "FAILED")
        || tests.some((test) => test.outcome === "FAILED"))
      return verdict("FAILED", "The candidate, build, regression test, or attempt failed.");
    if (!scopeMatches)
      return verdict("UNVERIFIED", "The candidate belongs to a different run or source snapshot.");
    if (candidate.applicability !== "APPLICABLE" || (job?.status === "UNVERIFIED" && job.attemptId === attempt?.id)
        || !attempt?.started || attempt.execution_status !== "COMPLETED" || attempt.failure_kind !== null)
      return verdict("UNVERIFIED", "A completed, applicable attempt is required.");
    if (!finding || finding.classification !== "QUALITY_REFACTOR" || finding.eligibility !== "ELIGIBLE"
        || finding.status !== "OPEN" || finding.subject_sha256 !== candidate.subject_sha256
        || selection?.kind !== "IssueSelection" || selection.eligibility !== "ELIGIBLE"
        || selection.subject_sha256 !== candidate.subject_sha256 || !selection.selected_finding_ids.includes(finding.id))
      return verdict("UNVERIFIED", "The selected finding and its baseline could not be matched.");
    const changedFilesMatch = candidate.changed_files.every((change) => {
      const file = filesById.get(change.file_id);
      return file?.path === change.path && file.sha256 === change.before_sha256
        && file.subject_sha256 === bundle.scope.baseline_sha256
        && !file.frozen && !file.protected_test && !file.is_symlink;
    });
    if (!files || !changedFilesMatch) return verdict("UNVERIFIED", "The diff artifact or its baseline files could not be verified.");

    const baselineTests = selection.baseline_test_result_ids.map((id) => currentRecords.get(id));
    const selectedSuites = new Set(baselineTests.flatMap((test) => test?.kind === "TestResult"
      && passingTest(test, bundle.scope.baseline_sha256) ? [test.suite_id] : []));

    const subject = candidate.output_snapshot_sha256;
    if (!subject || !candidate.output_manifest_artifact_id
        || artifacts.get(candidate.output_manifest_artifact_id)?.sha256 !== subject
        || !validations.length || validations.length !== candidate.validation_ids.length
        || !validations.every((item) => {
          const results = testsFor(item);
          const metrics = item.metric_ids.flatMap((id) => {
            const metric = currentRecords.get(id);
            return metric?.kind === "Metric" ? [metric] : [];
          });
          const securityFindings = item.security_finding_ids.every((id) => {
            const record = currentRecords.get(id);
            return record?.kind === "Finding" && record.subject_sha256 === subject
              && record.classification === "SECURITY_REVIEW";
          });
          return item.workspace_kind === "CANDIDATE_DERIVATIVE" && item.subject_sha256 === subject
            && item.workspace_manifest_artifact_id === candidate.output_manifest_artifact_id
            && item.execution_status === "COMPLETED" && item.build_status === "PASSED"
            && item.behavior_status === "PASSED" && candidate.behavior_status === "PASSED"
            && results.length > 0 && results.length === item.test_result_ids.length
            && results.every((test) => selectedSuites.has(test.suite_id) && passingTest(test, subject))
            && verifiedEvidence(item.evidence_ids, subject)
            && item.quality_outcome === "IMPROVED" && candidate.quality_outcome === "IMPROVED"
            && metrics.length === item.metric_ids.length && improvement(metrics, subject)
            && item.security_execution_status === "COMPLETED"
            && item.security_status === candidate.security_status
            && (item.security_status === "CLEAN" ? !item.security_finding_ids.length
              : item.security_status === "FINDINGS" && item.security_finding_ids.length > 0 && securityFindings)
            && item.security_finding_ids.length === candidate.security_finding_ids.length
            && item.security_finding_ids.every((id) => candidate.security_finding_ids.includes(id))
            && verifiedEvidence(item.security_evidence_ids, subject, true);
        }))
      return verdict("UNVERIFIED", "Snapshot-matched build, frozen tests, quality, or security evidence is incomplete.");

    if (snapshot.state !== "AWAITING_PATCH_APPROVAL" || !snapshot.id || job?.status !== "APPLICABLE"
        || job.attemptId !== candidate.attempt_id || attempts.at(-1)?.id !== attempt.id
        || job.allowedCandidateId !== candidate.id)
      return verdict("VERIFIED", "This candidate is outside the current approval allowlist.");

    return verdict("VERIFIED", null);
  }

  const candidates = await Promise.all(bundle.records.flatMap((record) =>
    record.kind === "PatchCandidate" ? [review(record)] : []));
  return { snapshot: structuredClone(snapshot), candidates };
}

export function preparePatchApproval(review: PatchReviewData, ids: readonly string[]) {
  const { snapshot, candidates } = review;
  if (snapshot.state !== "AWAITING_PATCH_APPROVAL" || !snapshot.id || !ids.length
      || new Set(ids).size !== ids.length) return null;

  const jobs = [];
  for (const id of ids) {
    const item = candidates.find((entry) => entry.candidate.id === id);
    if (!item || item.status !== "VERIFIED" || item.blocker || !sameScope(item.candidate.scope, snapshot.scope))
      return null;
    const { candidate } = item;
    const job = snapshot.jobs.find((entry) => entry.id === candidate.job_id);
    if (job?.status !== "APPLICABLE" || job.attemptId !== candidate.attempt_id || job.allowedCandidateId !== id)
      return null;
    jobs.push({ jobId: job.id, attemptId: candidate.attempt_id, patchId: id, diffSha256: candidate.diff_sha256 });
  }
  return {
    gate: "PATCH_APPROVAL" as const,
    snapshotId: review.snapshot.id,
    scope: review.snapshot.scope,
    selectedPatchIds: [...ids],
    jobs,
  };
}
