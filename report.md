# F11-RETRY #27 delivery report

- Taha Uğur Toyran (@tahaugurtoyran), rotation index 4
- Branch `feature/27-f11-retry`, pinned canonical main `7044db47d1860ee5a0bf50ba25b862a755a6517f`, repository ID `1391020028`
- [Issue #27](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/27) · [Parent #6](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/6) · [Task PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104)
- Accepted prerequisite [F11-VALIDATE #26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/26) · [Pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/1f77a7898ac38eb08b24f5360168583406559d87/report.md) · [Task PR #102](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102) · [Acceptance PR #103](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/103)

The new `backend/refactoring/retry/` worker reuses persisted Gate 1 approval, the existing SQLite write transaction, F09 scheduling and verified V0 workspaces, the F10 patch manager and F11 independent validation. Attempt history and transport events survive worker replacement. Egress uses the original masked target and guardrails. Candidate artifacts use the existing source-retention boundary. [Technical report](docs/F11-RETRY.md)

| Acceptance criterion | Evidence |
| --- | --- |
| Initial attempt plus at most two corrections, surviving restart | A real SQLite database accepts three proposal slots and blocks a fourth. Independent connections compete for one claim. Tests cover expiry, staged validation resume and redelivery. |
| Failure evidence stays bound to the same goal | Tests compare target, job, rule and masked input across attempts. They assert that only allowlisted feedback crosses the provider boundary. The Linux Java case checks an actual frozen regression and a succeeding correction. |
| Transport retries have separate accounting | Tests inject timeout, HTTP 429 and HTTP 503. They assert one unchanged proposal ordinal and durable retry timing. |
| Exhausted failure is ineligible for approval | The integration test exercises exhausted and unverified results through the worker entry point and asserts the approval accessor yields no candidate. |

## Local verification

Windows, CPython 3.13.17, uv 0.13.10, locked backend dependencies. Revision under test is the F11-RETRY working tree on the pinned baseline above.

| Check | Outcome |
| --- | --- |
| Ruff on the retry modules, patch manager and F11 tests | PASS |
| Focused F11 retry and candidate pytest matrix | PASS, 17 tests, 0 skips, 2 Docker-only cases deselected |
| Backend pytest suite | FAIL locally, 40 passed and 1 source-intake ZIP path case failed on Windows. The source-intake code and tests are outside this diff. |
| Governance unittest discovery | FAIL locally, 91 cases with 2 WinError 1314 symlink privilege errors. |
| Repository documentation, repository security and Git whitespace | PASS |
| Pilot SHA-256 integrity | PASS. V0 manifest `1650a915ea6516e52ac27c1a4c98a11d0ddd62155f41ec6a21835b0195311376`. Fixed manifest `d5f17c053d0e9d6f0e7e6a7b2a51c8039edbb42d8a0b025a46a9193740b63028`. The 11-case seal is `525ec7bf9deb64e9e867df6d845ca2d39d68fffb71282c37670f2d30e7343e4d`. |
| Real Linux Docker acceptance and hosted CI | NOT_RUN locally. Hosted PR and actual main-merge verification is required. |

Independent review was requested from @cakarburkayy on task PR #104. Merge-time review status and verified GitHub results will be pinned in the separate acceptance record. Registry acceptance and assignment changes follow verified task and acceptance CI.
