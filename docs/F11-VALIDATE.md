# F11-VALIDATE candidate validation

[Issue #26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/26) implements [FR-034 and FR-035](SRS.md) for one candidate at a time. The caller supplies the trusted CIR baseline and patch policy, F10 draft, exact analyzed source scope, and an optional sealed Java pilot and frozen suite. The entry point is `backend.validation.candidates.service.CandidateValidator.validate`.

## Inputs and execution

1. Revalidate the candidate and its Gate 1 selection against the approved CIR graph. Authorize its actor, run, V0 and dynamic-execution policy through the existing sandbox worker. Check the diff SHA-256, canonical hunks, before and after file hashes and source-only policy using the F10 guard. Apply in a separate V0 derivative, verify the output inventory, and bind the corresponding manifest to the CIR result.
2. For the Java pilot, map the uploaded source, POM and test to the F06 guest paths. The sealed POM, V0 source and fixed test are required. Verify the approved frozen manifest, ordered case inventory and file hashes against both guests. Run compile in isolation, then run baseline and candidate suites in fresh guests. Comparable PASS requires the same sandbox environment, exact frozen cases, actual test reports and an observed baseline PASS. Coverage uses the same JaCoCo source scope and records unavailable comparisons explicitly.
3. Re-run PMD/CPD on the same approved source paths and check the pinned tool version, configuration, runtime, rule set and original measurement scope. Require an unambiguous observation of the selected rule and baseline location before recording target improvement, no change or deterioration. Record the number of new quality observations.
4. Run the existing Gitleaks, Semgrep and offline OSV scanner policies against both versions. Compare tool versions, config digests and per-tool file scopes. Preserve redacted receipts and candidate finding IDs. A new finding keeps its evidence reference, and missing or incomparable scans yield incomplete security.

## Results and applicability

The result includes the CIR bundle, the updated candidate, safe facts and the generated artifact payloads. Evidence binds the derivative manifest, frozen suite, sandbox command and environment, scanner scope, and quality comparisons to their subject. Raw tool output and source bodies are excluded from receipts and delivery reports. Invalid or unavailable materialization returns a reason without a derivative result.

| Dimension | Applicable condition |
| --- | --- |
| Build and behavior | Isolated build succeeds and the exact frozen suite passes with comparable baseline evidence. |
| Quality | The selected rule improves under the same measurement context and no additional quality finding count appears. |
| Coverage | A comparable JaCoCo result shows no coverage percentage loss. |
| Security | Comparable deterministic scans complete and introduce no new finding. Existing findings remain visible. |

A known failure rejects the candidate. Unavailable evidence leaves it unverified. Corrective retries and combined validation belong to #27 and #29. The sealed Java pilot is the current dynamic adapter. Other components have unverified behavior until an approved adapter provides their build and frozen-suite evidence.

## Reproduce

```sh
uv sync --project backend --locked
uv run --project backend --locked ruff check --config backend/pyproject.toml \
  backend/validation/candidates tests/validation/test_f11_candidates.py
uv run --project backend --locked python -m pytest -q -c backend/pyproject.toml \
  --rootdir . tests/validation/test_f11_candidates.py -k 'not test_real_candidate'
uv run --project backend --locked python -m backend.analyzers.quality.distribution
uv run --project backend --locked python -m pytest -q -c backend/pyproject.toml \
  --rootdir . tests/language_adapters/quality/test_pmd_cpd.py::test_f11_remeasures_the_selected_rule_with_real_pmd
python -B experiments/java-pilot/verify_integrity.py
```

On Linux, build the pinned worker image and set `GENESIS_TEST_SANDBOX_IMAGE_ID` as in [the F06 acceptance workflow](../.github/workflows/f06-tests-acceptance.yml). The real F11 test uses the repository's sealed 11-case inventory suite and intentionally changes a return computation in a disposable uploaded fixture. It requires the build to pass and observed frozen tests to fail. The targeted PMD test invokes real pinned tools on a separate synthetic Java project. Scanner receipt test doubles exercise the gate decision, while the backend workflow runs the existing real scanner smoke checks. [Delivery evidence](../report.md)
