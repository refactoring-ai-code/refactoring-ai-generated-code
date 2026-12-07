import { describe, expect, it } from "vitest";
import type { TestResult } from "./contracts/types";
import { buildPatchReview, preparePatchApproval } from "./patchReviewModel";
import { patchReviewFixture } from "./patchReviewFixture";

describe("CIR patch review", () => {
  it("preserves file and evidence relationships and binds approval to exact IDs", async () => {
    const { payload, snapshot, artifacts } = await patchReviewFixture();
    const review = await buildPatchReview(payload, snapshot, artifacts);
    const [passing, failed, unverified, exhausted] = review.candidates;
    expect(review.candidates.map((item) => item.status)).toEqual(["VERIFIED", "FAILED", "UNVERIFIED", "EXHAUSTED"]);
    expect(passing.finding?.id).toBe("finding:quality");
    expect(passing.attempts.map((attempt) => attempt.execution_status)).toEqual(["COMPLETED", "FAILED", "COMPLETED"]);
    expect(passing.tests.map((test) => test.id)).toEqual(["test:candidate"]);
    expect(passing.files?.map((file) => file.path)).toEqual(["src/Main.java", "src/Helper.java"]);
    expect(passing.evidence.some((item) => item.id === "evidence:security")).toBe(true);

    expect(preparePatchApproval(review, ["patch:first"])).toEqual({
      gate: "PATCH_APPROVAL", snapshotId: snapshot.id, scope: payload.data.scope,
      selectedPatchIds: ["patch:first"],
      jobs: [{
        jobId: "job:first", attemptId: "attempt:review-correction",
        patchId: "patch:first", diffSha256: passing.candidate.diff_sha256,
      }],
    });
    for (const item of [failed, unverified, exhausted]) {
      expect(preparePatchApproval(review, [item.candidate.id])).toBeNull();
      expect(preparePatchApproval(review, ["patch:first", item.candidate.id])).toBeNull();
    }
    for (const ids of [[], ["patch:unknown"], ["patch:first", "patch:first"]]) {
      expect(preparePatchApproval(review, ids)).toBeNull();
    }
  });

  it.each([
    "missing validation", "combined validation", "missing tests", "skipped tests",
    "wrong test snapshot", "missing security evidence", "wrong security snapshot",
    "missing metrics", "missing diff", "changed diff",
  ])("leaves %s visible and prevents approval", async (problem) => {
    const { payload, snapshot, artifacts } = await patchReviewFixture();
    const validation = payload.data.records.find((record) => record.kind === "ValidationResult")!;
    const test = payload.data.records.find((record): record is TestResult =>
      record.kind === "TestResult" && record.id === "test:candidate")!;
    const proof = payload.data.records.find((record) => record.kind === "Evidence" && record.id === "evidence:security")!;
    switch (problem) {
      case "missing validation":
        payload.data.records.splice(payload.data.records.indexOf(validation), 1);
        break;
      case "combined validation":
        validation.validation_scope = "COMBINED";
        validation.workspace_kind = "FRESH_V0_COMBINATION";
        break;
      case "missing tests":
        validation.test_result_ids = ["test:missing"];
        break;
      case "skipped tests":
        test.passed = 1;
        test.skipped = 1;
        break;
      case "wrong test snapshot":
        test.subject_sha256 = snapshot.scope.baseline_sha256;
        break;
      case "missing security evidence":
        validation.security_evidence_ids = [];
        break;
      case "wrong security snapshot":
        proof.subject_sha256 = snapshot.scope.baseline_sha256;
        break;
      case "missing metrics":
        validation.metric_ids = [];
        break;
      case "missing diff":
        artifacts.clear();
        break;
      case "changed diff":
        artifacts.set("artifact:diff", "changed fixture bytes");
        break;
    }
    const review = await buildPatchReview(payload, snapshot, artifacts);
    expect(review.candidates[0]).toMatchObject({ candidate: { id: "patch:first" }, status: "UNVERIFIED" });
    expect(preparePatchApproval(review, ["patch:first"])).toBeNull();
  });

  it("blocks candidates outside the current job, scope, and workflow gate", async () => {
    const { payload, snapshot, artifacts } = await patchReviewFixture();
    const replaced = await buildPatchReview(payload, { ...snapshot, id: "fixture:replacement",
      jobs: snapshot.jobs.map((job) => job.id === "job:first" ? { ...job, allowedCandidateId: null } : job),
    }, artifacts);
    expect(replaced.candidates[0].status).toBe("VERIFIED");
    expect(preparePatchApproval(replaced, ["patch:first"])).toBeNull();

    const otherRun = await buildPatchReview(payload, {
      ...snapshot, scope: { ...snapshot.scope, run_id: "run:another" },
    }, artifacts);
    expect(otherRun.candidates[0].files).toBeNull();
    expect(preparePatchApproval(otherRun, ["patch:first"])).toBeNull();

    const advanced = await buildPatchReview(payload, { ...snapshot, state: "COMBINED_VALIDATION" }, artifacts);
    expect(preparePatchApproval(advanced, ["patch:first"])).toBeNull();

    const older = payload.data.attempts.find((attempt) => attempt.id === "attempt:review-correction")!;
    older.number = 1;
    const first = payload.data.attempts.find((attempt) => attempt.id === "attempt:first")!;
    first.number = 3;
    const staleAttempt = await buildPatchReview(payload, snapshot, artifacts);
    expect(preparePatchApproval(staleAttempt, ["patch:first"])).toBeNull();
  });
});
