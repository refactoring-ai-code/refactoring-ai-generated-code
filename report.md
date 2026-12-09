# F13-BASIC #30 delivery report

- Alperen Enes Yaman (@Yaman-A-E), rotation index 2. Canonical repository ID
  `1391020028`, task branch `feature/30-f13-basic`, pinned main
  `33e16b1c092be4e46929fa5116d198a72a7696e0`. The registered branch pattern
  uses `feature/<issue>-<slug>` for the dependency audit.
- [Issue #30](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/30),
  [task PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112),
  [technical report](docs/F13-BASIC.md).
  [Scope maintenance PR #111](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/111)
  added the two exact FastAPI registration and container packaging files.
- Native prerequisites #29 and #15 are completed and recorded as
  VERIFIED_COMPLETE. [F12-FINAL pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/757f0936966ee36bfa22427b23400cab5806c5cd/report.md),
  [predecessor technical evidence](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/757f0936966ee36bfa22427b23400cab5806c5cd/docs/F12-FINAL.md),
  [predecessor acceptance PR #110](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/110)
  and [F05-QUALITY proof](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/7eb46680082bf39f5c0efec9b380fdbd8b3d4618/docs/F05-QUALITY.md).

## Implementation and acceptance evidence

| Criterion | Delivered evidence |
| --- | --- |
| Same tool, definition, logical scope and fingerprints | `backend/reporting/comparison.py` checks persisted CIR evidence, scope and the canonical comparison fingerprint. The focused test covers a measured scope mismatch and missing evidence. |
| N/A, percent change and percentage points | Portable tests exercise 50→75, 0→5, 10→0, a zero measurement denominator, missing data and a real zero value. Both the HTML and History table use the backend comparison result. |
| Failures and new findings retained | `backend/reporting/history.py` reads existing run and retry records, including an earlier rejected attempt in the portable HTTP test. Gate 2's verified static reports and retained security finding IDs drive the finding projection. |
| Evidence, redaction and owner-only downloads | The History UI and the HTML route render the same run, source, metric and evidence IDs. FastAPI checks the existing owner identity and only exposes the ZIP identifier for an eligible final result. Foreign-owner requests and raw input/feedback absence are covered locally and in the real Java acceptance scenario. |

## Local and hosted verification

- Locked Python 3.13.17, focused report/API pytest suite: PASS, 6 tests, 0
  skips. Combined focused and existing backend run: 46 passed and 1 failed,
  0 skips. The existing Windows ZIP backslash test receives a path normalized
  during fixture ZIP creation. The Ubuntu backend result is required.
- Frontend `npm run check`: PASS, 69 tests, 0 skips; CIR parity, TypeScript
  and Vite build passed. Local Node 26.13.1 differed from CI's pinned 24.22.2.
- Ruff with the backend configuration, docs, repository hygiene and diff
  checks passed. The Windows governance suite ran 91 tests; 89 passed and
  2 symlink cases were blocked by WinError 1314. PR #111 passed the hosted
  Ubuntu governance, docs, security, pilot and dependency checks.
- The Java pilot integrity manifests and protected paths are checked locally.
  The Linux real Gate 2 acceptance, frontend/backend and other applicable CI
  run on the exact published revision. [Hosted task checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112/checks)

Independent review is requested on the task PR. Hosted checks and the separate
acceptance PR govern merge and handoff. Full advanced presentation remains
with F13-ADV. Current measurements without reproducible pairs display N/A.
