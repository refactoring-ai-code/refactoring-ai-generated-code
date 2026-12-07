# F12-REVIEW #28 delivery report

- Burkay Çakar (@cakarburkayy), rotation index 0. Repository ID `1391020028`, branch `feature/28-f12-review`, pinned main `117bb7523e32aaa906780b5ef381dd1dd1a85c6e`.
- [Issue #28](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/28) · [Parent #6](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/6) · [Task PR](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/compare/main...feature/28-f12-review) · [Technical report](docs/F12-REVIEW.md).
- Accepted prerequisites [F08-UI #21, task PR #57](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/57) and [F02-CONTRACT #11, task PR #52](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/52). Both are completed on GitHub and VERIFIED_COMPLETE in the registry. The historical #11 acceptance pins PR check evidence to the PR head. GitHub also confirms the actual merge `176de7ed5d77cc2571a73ce55c32b4121e70bf7e` and its main checks.
- Predecessor [F11-RETRY task PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104), [pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dacdf96e49bfb77134abcec51175e7c910103259/report.md), [pinned technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dacdf96e49bfb77134abcec51175e7c910103259/docs/F11-RETRY.md) and [acceptance PR #105](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/105). Both sealed Java jobs executed 34 cases without skips. The main backend retry passed after the initial Maven Central HTTP 429. [PR F06](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47562574449/job/145807049975) · [Main F06](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47563047407/job/145808485425)

## Delivered behavior

| Acceptance criterion | Evidence |
| --- | --- |
| Selected patch IDs and model, attempt and test evidence are visible | `PatchReview.tsx` exposes the chosen IDs, provider/model/technique, attempt history, independent behavior/quality/security dimensions and frozen test results. `PatchDiffPane.tsx` displays digest-bound file hunks in read-only Monaco. Fixture state tests and the Chrome smoke test passed. |
| Failed and unverified candidates are excluded from normal approval | `patchReviewModel.ts` requires the current job, active attempt, run/snapshot, allowlisted patch ID, intact diff and individual evidence. Tests cover failed, UNVERIFIED, exhausted, missing/invalid evidence, stale snapshots and a closed approval gate. |
| Draft export is separate | The draft button exports a metadata-only JSON receipt for the inspected candidate. A failed fixture candidate exported with FAILED and combined validation NOT_RUN in both the state test and Chrome. |
| UI state tests use contract fixtures | The 17 added cases derive from the approved CIR sample. Contract copies and generated types matched canonical inputs. Authenticated integration and combined validation are assigned to #29. |

## Local verification

The tested frontend tree is `cceb842fe27d245961283d7f0f034e4b22c35b9e`, based on the pinned main above. The frontend checks and production-preview smoke test ran on Windows with Node 24.22.2, npm 11.19.1 and Chrome 158.0.8127.37. Governance ran under Ubuntu WSL, Python 3.14.4.

| Check | Outcome |
| --- | --- |
| `npm ci --ignore-scripts` | PASS with the existing lockfile |
| `npm run check` | PASS. Contract copies and types matched, 68 Vitest cases across 7 files passed without skips, and TypeScript/Vite built the frontend. Vite reported its chunk-size warning. |
| Chrome against the production preview | PASS. Rendered Monaco change and read-only input, switched files, excluded all three ineligible states, reset the old selection, confirmed fixture approval and downloaded the draft. Tested at 1440px and 390px. No write requests. |
| `python3 -B -m unittest discover -s tests/governance` | PASS, 91 tests without skips. Ubuntu WSL provided symlink support. |
| `python -B scripts/governance/check_docs.py`, `python -B scripts/governance/security_check.py`, Git whitespace | PASS. The documentation check ran on a clean export of the staged tree because the script also scans installed dependency Markdown in a populated checkout. |
| `python -B experiments/java-pilot/verify_integrity.py` and protected diff | PASS. V0 manifest `1650a915ea6516e52ac27c1a4c98a11d0ddd62155f41ec6a21835b0195311376`. Fixed-tests manifest `d5f17c053d0e9d6f0e7e6a7b2a51c8039edbb42d8a0b025a46a9193740b63028`. Neither CIR fixtures nor protected pilot inputs changed. |
| Compose configuration and full stack | Configuration PASS. Local stack NOT_RUN because the Docker Desktop Linux engine was unavailable. Applicable hosted stack and pilot jobs are required. |
| Supplemental `npm audit` | FAIL. The unchanged lockfile reports two high-severity entries for Monaco and its DOMPurify dependency. The repository security check is tracked separately. |
| Live Gate 2, combined validation and final ZIP | NOT_RUN. Scheduled for #29. |

The task PR requests independent review from @caferkilinc. Exact head and main-merge CI results and review status will be recorded after the task merge in a separate acceptance PR. The registry remains assigned to @cakarburkayy pending verified acceptance.
