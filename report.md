# F08-INTEGRATE handoff

[F08-INTEGRATE #22](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/22)
is assigned to Alperen Enes Yaman (@Yaman-A-E), rotation index 2. The task
branch is `feature/22-f08-integrate` and the verified implementation base is
`ebaae64c66c75e5d7c00877a28b7e2cde5f40148`. The canonical repository ID is 1391020028.
The live issue is assigned to the registry owner. Its four accepted native
dependencies match [the registry](.github/task-plan.json) and
[acceptance evidence](.github/acceptance.json).

| Prerequisite | Trusted task PR |
|---|---|
| #21 F08-UI | [PR #57](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/57) |
| #15 F05-QUALITY | [PR #71](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/71) |
| #17 F06-TESTS | [PR #77](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/77) |
| #18 F07A-SCAN | [PR #84](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/84) |

The predecessor's [pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/eab4867ddb4392b1609aa4892120f066fb9bcd6b/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/eab4867ddb4392b1609aa4892120f066fb9bcd6b/docs/F07A-SCAN.md)
were reviewed. The #84 publication contains implementation commit
`1a214aef046fbcf3866df1f2391ceccef9bb8150` and package fix at final head
`72aa62fb7c0a86985fa01f765511ed67ed23d0b2`. PR and
[main](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/eab4867ddb4392b1609aa4892120f066fb9bcd6b/checks)
CI passed their eight and seven applicable checks. Both backend logs show
three real Gitleaks, Semgrep and OSV-Scanner product cases with zero skips.
The acceptance record entered main through
[PR #86](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/86).
The previous PRs requested review and had no submitted review by merge.
The published commits and PRs establish publication evidence. A separate push
event was unavailable. Closed-PR dependency-audit skips were outside the
required open-PR run. [PR #87](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/87)
set the task paths and did not advance rotation.

## Delivery

- [Operator analysis](backend/api/issue_analysis.py) binds the owner's immutable
  upload to server-generated run and analysis IDs. It publishes actual PMD/CPD
  findings and evidence from the existing isolated Java test worker.
- [HTTP routes](backend/api/analysis_routes.py) and [Gate 1](backend/api/issue_selection.py)
  read verified V0, enforce policy and return CIR 1.0.0 results or static
  errors. [Migration 0003](backend/storage/migrations/versions/0003_issue_selection.py)
  adds the analysis and selection tables. The approval, selection, audit
  transition and idempotency record use one transaction.
- [Issue Explorer](frontend/src/App.tsx) and [live client](frontend/src/liveAnalysis.ts)
  load owner-authorized source ranges, keep fixture mode explicit and confirm
  or reload a durable selection. The Compose frontend uses the backend
  service address for its same-origin proxy.
- [HTTP tests](backend/tests/test_issue_selection.py), [Linux acceptance tests](tests/validation/test_f08_issue_selection.py)
  and [frontend tests](frontend/src/liveAnalysis.test.ts) cover the new interfaces.

| Registry criterion | Evidence | Local result |
|---|---|---|
| Real analysis ID and immutable selection snapshot saved | A real upload binds V0, analysis, run, Git tree, full finding fingerprint and observed 11-case suite. SQLite stores the canonical selection and receipt. The IDs returned to the browser come from the server. | PASS |
| Security or broken-baseline bypass request rejected server-side | The source-bound endpoint rejects an out-of-scope finding reference, wrong actor and stale fingerprint. CIR tests reject security-classified selection with fresh hashes. The real sandbox's failed suite and a denied dynamic execution case each block approval with zero approval, selection or job writes. | PASS |
| Repeated selection is idempotent | Two concurrent requests and a sequential replay return the same selection and approval IDs. SQLite has one selection, one approval and zero jobs. A changed request reusing the key conflicts. | PASS |
| Real upload-to-selection integration evidence | Authenticated folder upload, actual PMD finding, real isolated JUnit baseline, read-only source, one-time browser session exchange and durable selection run together in the Linux acceptance module. | PASS |

## Verification

| Command or check | Environment and result |
|---|---|
| Locked pytest for backend/tests, tests/validation, .github/scanners/test_smoke.py and tests/language_adapters | Linux x86-64, Python 3.13.17, uv 0.13.7, Docker 29.6.2 and PMD/CPD 7.29.0. 105 passed, zero skipped, exit 0. JUnit evidence is final-linux.xml from the local run. The three real F07A product scanner tests passed. |
| npm --prefix frontend run check | Node 24.22.2, npm 11.19.1 in the pinned image. 51 passed, zero skipped, build exit 0. |
| tests/contracts/run_checks.py and backend.core.schemas.export --check | Python 3.12.14. 55 passed, zero skipped, deterministic exports current, exit 0. |
| Docker Compose config, build, health and Vite analysis proxy | Docker 29.6.2 Linux Engine, packaged backend and frontend. All three services healthy. The proxy returned a real CIR 1.0.0 403 for the HTTP request from a container peer. Authenticated integration used the existing HTTPS boundary in the API tests. |
| Ruff, governance, docs, hygiene, pinned Java integrity and git diff --check | 85 Linux governance tests passed, zero skipped. Ruff, staged-export docs, repository hygiene, Java pilot byte integrity and staged diff checks passed. The trusted path rule verified 26 file paths. |

The stock Windows zip writer normalizes a backslash in the existing unsafe
archive test before the API sees it. The applicable Linux suite exercises the
original negative path. The first Linux harness lacked Git for one security
test. The final harness included it. The sealed source and fixed tests pass
the original integrity tool. The uploaded test variants use separate bytes.
V0 downloads and raw scanner output remain under their existing ownership and
artifact boundaries.

See the [technical report](docs/F08-INTEGRATE.md) for reproducing the trusted
worker, session and API flow. Approval is verified for the accepted Java
Inventory pilot suite. Broader source profiles remain blocked when the
trusted worker has no passing baseline. The task ends after first approval
and its audit transition.

[Task PR by branch](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pulls?q=is%3Apr+head%3Afeature%2F22-f08-integrate). Hosted checks and independent review are recorded on the task
PR. Hosted CI is pending at report publication. `HANDOFF_ACCEPTED` is pending
a separate acceptance record. @ismail-cevik is the conditional next owner
after that record is accepted.
