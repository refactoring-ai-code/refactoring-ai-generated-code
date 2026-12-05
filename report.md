# F11-VALIDATE #26 delivery report

- Developer İsmail Çevik (@ismail-cevik), rotation index 3
- Branch `feature/26-f11-validate`
- Canonical baseline `80a4ba839b879a9a65efedd4c5a9f9d9674dd860`, repository ID `1391020028`
- [Issue #26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/26) · [Task PR #102](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102)
- Accepted predecessors [F06-TESTS #17](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/77), [F07A-SCAN #18](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/84) and [F10-PATCH #25](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100). Live parent is #6 and live dependencies are #17, #18 and #25. See the [pinned patch delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/78c23df42d6f85d91cf871f5eb0081b2005fefcd/report.md) and [pinned acceptance records](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/80a4ba839b879a9a65efedd4c5a9f9d9674dd860/.github/acceptance.json).

## Candidate validation

`backend/validation/candidates/` validates the F10 CIR graph and scoped artifact against trusted `PatchPolicy`, then checks and applies the exact diff to a dedicated verified derivative. The baseline remains in a separate verified workspace. Dynamic execution reuses the frozen Java inventory pilot and the F06 Docker boundary. Existing PMD/CPD and deterministic F07A scanners provide static evidence. Every materialized validation returns an evidence-linked CIR `ValidationResult` with artifacts and a resulting `PatchCandidate`. See the [technical report](docs/F11-VALIDATE.md).

| Acceptance criterion | Evidence |
| --- | --- |
| Separate behavior, quality, applicability and security states | Local F11 matrix covers successful behavior with unchanged/incomparable quality, incomplete scanning, new findings and a regression despite improved quality. |
| Build success requires independent frozen regression proof | Local missing-report and failed-test cases. The real Docker F11 case in `f06-tests-acceptance` compiles the candidate, runs V0 and candidate against the same 11-case suite, and requires a regression result. |
| Re-measure the target under the same rule set | Real PMD 7.29.0 test passed on two copies of the same scope. The selected rule count was 1 on V0 and 0 on the candidate. The fixture matrix also verifies rule changes produce NOT_COMPARABLE. |
| Report and gate new risks and coverage loss | The fixture matrix checks linked new security findings and a comparable JaCoCo coverage decrease. It also verifies malformed diff, unauthorized paths, output hash mismatch, V0 mismatch and workspace isolation. |

## Verification

Windows, CPython 3.13.17, uv 0.13.7, locked backend environment. Revision under test is the F11 working tree on the canonical baseline above. Tests use synthetic patch data with no provider calls.

| Check | Outcome |
| --- | --- |
| Ruff on candidate modules, validation tests and PMD integration test | PASS |
| F11 focused candidate tests, excluding the Docker-only case | PASS, 13 cases, zero skips |
| Real PMD selected-rule re-measurement | PASS, 1 case, zero skips |
| Expanded backend and validation run | FAIL, 57 passed, 1 source-intake failure (`src/A.py` with `SRC/B.py`), 3 F08 setup errors for missing Docker, 1 F11 Docker case deselected. The source-intake implementation and its tests remain outside F11's diff. |
| Local governance discovery | FAIL, 91 cases with 2 Windows symlink privilege errors (WinError 1314). The Linux governance workflow supplies the applicable hosted check. |
| Documentation and repository security checks | PASS |
| V0 and fixed-test SHA-256 integrity and diff whitespace | PASS. V0 manifest `1650a915ea6516e52ac27c1a4c98a11d0ddd62155f41ec6a21835b0195311376`, fixed manifest `d5f17c053d0e9d6f0e7e6a7b2a51c8039edbb42d8a0b025a46a9193740b63028`. The F11 tests also check the workspace snapshot on every attempt. |
| Real Linux Docker, hosted backend/PMD/security and dependency checks | NOT_RUN locally for Docker. Hosted evidence will be recorded at the task PR and actual main merge. |

The deterministic security rules retain their existing language and advisory scope. An unavailable scanner, unsupported scope or missing advisory database leaves security incomplete and prevents applicability. The Java dynamic execution path is restricted to the sealed inventory pilot. Predecessor F10's failed flat-format provider responses and passing structured-hunk result remain documented in its pinned report.

Independent review was requested from @caferkilinc on the task PR. The review state at merge will be captured in the acceptance record. After applicable checks pass on the final PR head and actual main merge, the separate acceptance PR records the pinned delivery evidence before any issue closure or rotation change.
