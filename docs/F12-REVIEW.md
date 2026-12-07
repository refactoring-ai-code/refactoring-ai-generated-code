# F12-REVIEW · Patch review and second approval

[F12-REVIEW #28](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/28) implements FR-037 and FR-038 in the [Turkish SRS](SRS.md). In the frontend fixture workspace, choose **Open patch review fixture**. The screen uses synthetic CIR 1.0.0 inputs derived from the [approved contract sample](contracts/examples/result.json).

## Review and evidence

- Each candidate shows its finding and rule, job, attempts, provider/model, technique and independent behavior, quality and security outcomes. The attempt history retains failures. Validation, frozen test counts and evidence receipts stay linked to their candidate.
- The consumer checks the received diff artifact SHA-256 against the CIR candidate and artifact manifest before displaying it. It reads the canonical F10 unified diff, groups hunks by file, and preserves hunk line numbers. Monaco is read-only. The fallback displays the same unified hunk when the editor fails to load.
- The review distinguishes VERIFIED, FAILED, UNVERIFIED and EXHAUSTED. Missing or mismatched validation, test, metric, scanner evidence or diff data blocks normal approval and leaves the candidate visible. Candidate validation must reference an individual derivative and its observed manifest.

## Approval and draft receipts

`ApprovalSnapshot` is a local consumer input. It binds an immutable snapshot ID, the full CIR run scope, workflow state and each current job's attempt and allowed candidate ID. It consumes the current fixture's CIR records and the supplied diff artifacts. Replacing the snapshot clears both checked IDs and any prepared approval. Proposal creation requires `AWAITING_PATCH_APPROVAL`, current allowlisted IDs and individual evidence. The local `PATCH_APPROVAL` proposal carries the chosen patch IDs, job/attempt IDs and diff digests.

The separately labelled draft action downloads a `PATCH_REVIEW_DRAFT` JSON receipt for the inspected candidate, including failed or unverified candidates. It records `combinedValidation: NOT_RUN` and contains metadata only. Both actions are local to the fixture. [F12-FINAL #29](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/29) owns authenticated integration, a fresh V0 combination, combined validation and the final ZIP.

## Reproduce

Use Node 24.22.2 and npm 11.19.1 in `frontend/`.

```sh
npm ci --ignore-scripts
npm run check
npm run preview -- --host 127.0.0.1
```

The fixture state tests exercise selected IDs, attempt/model and test evidence, unavailable or stale results, failed and exhausted jobs, separate draft download, and fallback/line addressing behavior. See the [delivery report](../report.md) for measured results and the environment.
