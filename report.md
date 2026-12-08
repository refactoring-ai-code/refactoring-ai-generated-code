# F12-FINAL #29 delivery report

- Cafer Tayyar Kılınç (@caferkilinc), rotation index 1. Repository ID `1391020028`, branch `feature/29-f12-final`, pinned main `220965fa175b47ca42021acea6aa0aca6faaebfc`.
- [Issue #29](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/29) · [Parent #6](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/6) · [Technical report](docs/F12-FINAL.md) · [Draft task PR #108](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/108).
- Accepted native prerequisites [F11-VALIDATE #26 / PR #102](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102), [F11-RETRY #27 / PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104), and [F12-REVIEW #28 / PR #106](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/106). GitHub records each issue as completed and the registry records each as VERIFIED_COMPLETE. [Pinned acceptance registry](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/220965fa175b47ca42021acea6aa0aca6faaebfc/.github/acceptance.json).
- Immediate predecessor [pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/a496c2a2662935e938248dfdc8b2f0feff7188f8/report.md), [pinned technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/a496c2a2662935e938248dfdc8b2f0feff7188f8/docs/F12-REVIEW.md), [PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/aa648f625c090c1bb6685b93f3163a62cbe84d50/checks), [actual main checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/a496c2a2662935e938248dfdc8b2f0feff7188f8/checks), and [acceptance PR #107](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/107). F12-REVIEW passed the 68-test frontend suite and used local fixture approvals. An independent review was requested and no review appeared at merge.

## Implementation

- `backend/validation/finalize/` joins the owning run, recorded Gate 1, current F11 attempts, validated evidence and selected diff identities. It serializes approval and retry claims in SQLite and records UTC audit events using the existing workflow.
- `backend/validation/finalize/merge.py` applies exact approved edits in original line coordinates after verifying each diff and the before/after hashes. The combined workspace and archive use the original file inventory. The sandbox never receives a mutable V0.
- `backend/validation/finalize/validation.py` reruns build, frozen regression, coverage, PMD, CPD and security assessment on the new workspace. COMBINED records have their own subject and evidence references. Unverified, conflicting or failed runs receive no final artifact.
- `backend/api/analysis_routes.py` exposes authenticated approval and owner-bound ZIP download. Existing source intake, Gate 1 and CIR fields remain compatible. The additive payload table follows Gate 1 retention. A full source checkout on the Linux worker provides the new validation modules. Combined quality reuses the recorded scan scope when it includes the frozen Java test. The test is still protected against changes.

## Acceptance evidence

| Criterion | Result |
| --- | --- |
| Individually passing, jointly failing patches are rejected | Real acceptance scenario is in `test_f12_final.py`. On Ubuntu, both independent derivatives passed all 11 frozen cases. The combined derivative built, failed the frozen suite and withheld the ZIP. The first hosted job still failed a redundant test-path assertion after those assertions completed. That assertion was removed; the exact-combination test passed. |
| Mandatory regression, build, static and security rerun | The original Java/Maven scope gap is addressed by maintenance PR #109. Its Linux F06 job passed 36 tests, including the real scanner scope checks, with zero skipped. Real PMD and CPD found zero observations on the unchanged sealed V0. The positive acceptance test uses a second, separately pinned Java input with a real eligible PMD finding. This fixture preserves the original protected V0, POM and frozen suite. |
| V0 and frozen hashes unchanged | PASS for the protected tree diff and both integrity manifests on the checked local tree. |
| Final ZIP contains only selected changes and is downloadable again | HTTP acceptance coverage exercises replay, foreign owners and withheld artifacts. The revised test exercises the ZIP gate with real Java and security scans and controlled static quality evidence. The second fixed input exercises the complete path with real static, security, build and regression receipts. Acceptance requires its hosted result. |

## Local verification

The working tree was based on the pinned main above. Local Python 3.13.17
used the existing locked dependencies. Docker Desktop 29.6.1 provided a
LinuxKit arm64 test environment. The sandbox image built from the existing
pinned Dockerfile after retrying an image registry timeout.

| Command or check | Result |
| --- | --- |
| `uv sync --project backend --locked` | PASS |
| `pytest backend/tests` | PASS, 41 tests with zero skips on macOS |
| Portable F11, validation report and exact-combination tests | PASS, 22 tests, five nonportable scenarios deselected |
| Local owner approval and download tests with generated runner/scanner receipts | PASS, 2 scenarios. Owner access, foreign denial, stale snapshot/job/diff, concurrent replay, ZIP bytes, missing CPD and expiration were exercised. This run uses fixture Java reports. |
| F06 validation suite, initial LinuxKit run | FAIL, 23 passed, 11 failed, 4 setup errors; zero skips. The sealed guest rejected the environment before Java execution because network mode none still exposed kernel tunnel interfaces. The initial HTTP test setup also failed to construct a complete F11 candidate. The revised setup uses F11's existing retry dispatcher and the supported HTTPS test origin. |
| Ruff, local documentation and repository security checks | PASS. Repository hygiene is separate from product scanner evidence. |
| `python3 -B -m unittest discover -s tests/governance` | PASS, 91 tests, zero skips |
| `python3 -B experiments/java-pilot/verify_integrity.py` and protected diff | PASS. V0 manifest `1650a915ea6516e52ac27c1a4c98a11d0ddd62155f41ec6a21835b0195311376`, fixed-tests manifest `d5f17c053d0e9d6f0e7e6a7b2a51c8039edbb42d8a0b025a46a9193740b63028`. CIR fixtures and security rules were preserved. |
| Compose configuration and backend image build | PASS. The current Compose image lacks the full validation runtime. |
| First Ubuntu F06 run | FAIL, 35 passed, 3 failed, zero skips. The failing assertions were the redundant fixed-test path and the HTTP fixture transport. The corrected HTTP scenarios passed locally with controlled runner reports. [First hosted F06 job](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/48091498730/job/147566048933). |

## Review and handoff state

Independent review was requested from @cakarburkayy. Follow the [draft PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/108/checks) for results on the latest revision. Java and offline Maven coverage are verified in the maintenance PR. The approved Linux host launcher provides the full-source runtime. Task merge requires hosted evidence for the positive test. Separate acceptance follows main CI. The project registry remains assigned to @caferkilinc.
