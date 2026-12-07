import type { PatchCandidate } from "./contracts/types";
import { buildPatchReview, type ApprovalSnapshot } from "./patchReviewModel";
import { fileHash, readResult, scenarioPayload } from "./workspace";

// UI-only derivative of the approved CIR fixture. F10's canonical headers
// use a trailing tab; the first hunk includes the original CRLF line.
const diff = [
  "--- a/src/Main.java\t", "+++ b/src/Main.java\t", "@@ -1,2 +1,2 @@",
  " \tα😀x\r", "-next", "+reviewed",
  "--- a/src/Helper.java\t", "+++ b/src/Helper.java\t", "@@ -1,1 +1,1 @@",
  "-helper()", "+delegate()", "",
].join("\n");

export async function patchReviewFixture(revision = 0) {
  const payload = readResult(scenarioPayload("contract"), "FIXTURE");
  const { data } = payload;
  const candidate = data.records.find((record): record is PatchCandidate => record.kind === "PatchCandidate")!;
  const diffArtifact = data.artifacts.find((item) => item.id === candidate.diff_artifact_id)!;
  diffArtifact.sha256 = candidate.diff_sha256 = await fileHash(diff);
  candidate.changed_files[0].after_sha256 = await fileHash("\tα😀x\r\nreviewed\n");
  candidate.changed_files.push({
    file_id: "file:helper", path: "src/Helper.java", operation: "MODIFY",
    before_sha256: await fileHash("helper()\n"), after_sha256: await fileHash("delegate()\n"),
  });

  const firstAttempt = data.attempts.find((item) => item.id === candidate.attempt_id)!;
  const correction = { ...firstAttempt, id: "attempt:review-correction", number: 3 };
  data.attempts.push(correction);
  candidate.attempt_id = correction.id;

  const currentJob = {
    id: candidate.job_id, attemptId: correction.id, status: "APPLICABLE" as const,
    allowedCandidateId: candidate.id,
  };
  const snapshot: ApprovalSnapshot = {
    id: "fixture-patch-review-" + (revision + 1),
    scope: { ...data.scope },
    state: "AWAITING_PATCH_APPROVAL",
    jobs: [currentJob],
  };

  const candidateValidation = data.records.find((record) => record.kind === "ValidationResult")!;
  const candidateTest = data.records.find((record) => record.kind === "TestResult" && record.id === "test:candidate")!;
  if (candidateTest.kind !== "TestResult") throw new Error("Fixture test result is missing.");

  const otherJobs = (["REJECTED", "UNVERIFIED", "EXHAUSTED"] as const).map((status) => {
    const suffix = status.toLowerCase();
    const jobId = "job:" + suffix;
    const ordinal = status === "EXHAUSTED" ? 3 : 1;
    const attemptId = "attempt:" + suffix + "-" + ordinal;
    const unverified = status === "UNVERIFIED";
    data.attempts.push(...Array.from({ length: ordinal }, (_, index) => ({
      id: "attempt:" + suffix + "-" + (index + 1), job_id: jobId, number: index + 1,
      started: true, execution_status: unverified ? "INCOMPLETE" as const : "FAILED" as const,
      failure_kind: unverified ? null : "TEST_FAILURE" as const,
      reason: unverified ? "Synthetic validation did not complete." : "Synthetic regression during correction.",
      evidence_ids: [], artifact_ids: [],
    })));
    const patchId = "patch:" + suffix;
    const hasRegressionResult = status === "REJECTED";
    const validationId = "validation:rejected";
    const testId = "test:rejected";
    if (hasRegressionResult) {
      data.records.push(
        { ...candidateTest, id: testId, outcome: "FAILED", passed: 1, failed: 1 },
        { ...candidateValidation, id: validationId, candidate_ids: [patchId],
          test_result_ids: [testId], behavior_status: "FAILED", behavior_reason: "Synthetic frozen-test regression." },
      );
    }
    data.records.push({
      ...structuredClone(candidate), id: patchId, job_id: jobId, attempt_id: attemptId,
      applicability: unverified ? "UNVERIFIED" : "REJECTED",
      behavior_status: hasRegressionResult ? "FAILED" : "UNVERIFIED",
      output_snapshot_sha256: hasRegressionResult ? candidate.output_snapshot_sha256 : null,
      output_manifest_artifact_id: hasRegressionResult ? candidate.output_manifest_artifact_id : null,
      output_snapshot_reason: hasRegressionResult ? null : "Synthetic candidate validation is unavailable.",
      quality_outcome: hasRegressionResult ? candidate.quality_outcome : "NOT_COMPARABLE",
      security_status: hasRegressionResult ? candidate.security_status : "NOT_RUN",
      validation_ids: hasRegressionResult ? [validationId] : [],
      rejection_reasons: [unverified ? "VALIDATION_UNAVAILABLE" : "REGRESSION"],
    });
    return { id: jobId, attemptId, status, allowedCandidateId: null };
  });

  return { payload, snapshot: { ...snapshot, jobs: [currentJob, ...otherJobs] },
    artifacts: new Map([[diffArtifact.id, diff]]) };
}

export async function loadPatchReviewFixture(revision: number) {
  const { payload, snapshot, artifacts } = await patchReviewFixture(revision);
  return buildPatchReview(payload, snapshot, artifacts);
}
