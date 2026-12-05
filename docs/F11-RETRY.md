# F11-RETRY bounded candidate correction

[F11-RETRY #27](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/27) implements FR-036 in the [Turkish SRS](SRS.md). The trusted worker entry point is `backend.refactoring.retry.service.RetryRequests.run`. It takes the existing `PatchRequest`, reopens the stored Gate 1 decision, checks cloud consent, and submits the same reviewed jobs to the F09 scheduler. Every generated patch uses the F10 scope guard and goes through [F11 candidate validation](F11-VALIDATE.md).

## Reservation and redelivery

- The existing SQLite workflow database serializes reservations by run, finding and attempt number. The worker initializes additive retry tables in the same transaction. Each reservation also has a CIR attempt ID in the existing workflow ledger. A digest binds the job inputs, provider limits, reviewed masks, file scope, sandbox image, and frozen validation inputs across delivery and restart.
- One initial proposal and two corrections are allowed. A verified rejection supplies the next attempt's feedback. A reserved attempt resumes with the same ID after its claim expires. A staged patch resumes validation with its saved artifact. An interrupted provider call with an unknown outcome leaves the slot unverified to avoid a second dispatch of that proposal. Lease tokens prevent a stale worker from publishing a result.
- At most three provider deliveries per slot use a separate transport history. Timeouts, rate limits and provider errors carry sanitized status codes and bounded retry timing. A positive `Retry-After` leaves the job in `TRANSPORT_PENDING` until the caller redelivers at the recorded time. A transport-only failure has no started proposal in the attempt history.
- Each proposal starts from a verified workspace derived from immutable V0. The candidate validator stages another dedicated derivative and independently checks its frozen suite, quality scope and security evidence. The next prompt preserves the original target, file aliases and masks. It adds the previous ordinal and allowlisted reason and status fields. Evidence IDs remain in the local history. Provider responses, explanations, source bodies and raw diagnostics stay out of the log.

## Result and retention

The retry result distinguishes `EXHAUSTED`, `UNVERIFIED` and transport states. An exhausted job retains the three rejected attempts. `RetryResult.for_final_approval()` supplies the individual candidate only when the latest attempt is applicable, its behavior passed, and its diff matches the validated digest. The return value includes the scoped diff and its validation evidence. Gate 2 review and combined validation consume their own evidence in their respective tasks.

Candidate artifacts and validation receipts are stored separately under the owning Gate 1 selection. The existing intake purge deletes the selection and cascades to these payloads. Bounded attempt and failure metadata remains available for audit. The persistence format stores the admitted guarded diff and normalized F11 receipts. The provider explanation is discarded.

## Reproduce

```sh
uv sync --project backend --locked
uv run --project backend --locked ruff check --config backend/pyproject.toml \
  backend/refactoring/retry backend/refactoring/patch_manager.py tests/validation
uv run --project backend --locked python -m pytest -q -c backend/pyproject.toml \
  --rootdir . tests/validation/test_f11_retry.py tests/validation/test_f11_candidates.py \
  -k 'not test_real'
python -B experiments/java-pilot/verify_integrity.py
git diff --check
```

The [F06 Linux acceptance workflow](../.github/workflows/f06-tests-acceptance.yml) supplies the pinned Docker worker image. The real retry case uses a scripted provider with synthetic patches, compiles each candidate, and runs V0 and the independent derivatives against the same sealed 11-case Java suite. It exercises a regression followed by a passing correction and replay of the persisted decision. The test supplies deterministic quality and scanner fixtures. The backend workflow independently runs the real scanner and PMD checks. [Delivery report](../report.md)
