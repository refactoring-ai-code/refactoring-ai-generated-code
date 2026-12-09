# F14-PY #32 delivery report

- Taha Uğur Toyran (@tahaugurtoyran), rotation index 4. Canonical repository ID 1391020028.
  Branch `feature/32-f14-py`, pinned main `bf322026866c5fc03c3ed8e7db1157ebebf2c1cc`.
- [Issue #32](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/32),
  [task PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117)
  and [technical report](docs/F14-PY.md). [Scope PR #116](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/116)
  merged and passed main CI before implementation began.
- Native prerequisites [F04-JAVA #14](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/67)
  and [F13-BASIC #30](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112)
  are closed/completed and VERIFIED_COMPLETE in the pinned registry and acceptance record.
  The predecessor's [pinned report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/287367e7c1ddc4f548d77e5a4c7c974725f6dd29/report.md)
  and [technical evidence](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/287367e7c1ddc4f548d77e5a4c7c974725f6dd29/docs/F13-ADV.md)
  record the accepted Java evidence flow and delivery limits.

## Acceptance evidence

| Criterion | Delivery and verification |
| --- | --- |
| Real Python fixture parse and quality | `backend/language_adapters/python/` and the shared analysis entry point emit validated CIR using CPython AST, LibCST and Ruff. The local fixture test verifies exact V0 bytes, CRLF with an astral scalar, lexical symbols, and a real Ruff F401 finding. A malformed fixture verifies syntax failure without invented symbols. |
| Isolated pytest and coverage.py | `SandboxWorker` routes a sealed Python suite to the existing Linux Docker boundary. The F06 acceptance job runs a two-case fixture and checks coverage.py's four executable covered statements and separate report digests. The local missing-image case verifies unavailable test and coverage capabilities. Real Docker verification is required on the final PR and merge revisions. |
| Dynamic uncertainty and capability gates | Rebound, decorated, attribute and computed call targets remain unresolved. The adapter withholds unsupported safe patching and unmeasured capabilities. Tests verify missing Ruff and Docker evidence. |
| Java E2E regression | The Java parser, compiler, frozen tests and reporting profile remain on their existing paths. The changed-path F06 job runs the existing Java sandbox and application regressions alongside the Python fixture. Final PR and main evidence is required. |

## Local verification

- Windows with uv 0.13.7, locked Python 3.13.17, LibCST 1.9.0, pytest 9.2.0
  and Ruff 0.17.4. The focused adapter, routing, coordinate and missing-sandbox
  suite passed 20 tests. One real Docker test was deselected locally.
  The frozen-suite test verifies that mismatched case IDs cannot be measured.
- The backend health and integration suite passed 40 tests and reproduced one
  existing Windows failure. The ZIP test builder normalizes a backslash before
  the API sees it. Linux `backend-checks` is required.
- The validation sample passed 30 tests. Two real Java cases could not start
  because this host has no configured Linux acceptance image. They are required
  in the hosted F06 job.
- Ruff, diff checks, documentation and repository hygiene passed. The local
  governance suite ran 91 tests with two Windows symlink-privilege errors.
  The Linux governance result is required. The Java pilot integrity check
  matched all five original source files and the fixed test.
- Focused runs exposed an incomplete metric fingerprint, a fixture literal
  and an evaluated type-only annotation. These were corrected before the
  successful focused run. The scope PR's first pilot attempt hit a Maven
  Central rate limit and the one retry and resulting main check passed.
  The first task PR F06 attempt stopped before tests because the Docker build
  context excludes new files by default. The same wheel pins now live in the
  scoped Dockerfile. The mixed-routing regression asserts the Java parser's
  original input and the separate Python symbol and adapter registration.

The [Linux F06 run on 736424e](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/48425685749/job/148738555895)
passed 56 tests without skips, including eight Java sandbox cases and the
Python fixture. The fixture recorded two passing pytest cases and four of
four covered statements. The subsequent sealed-case check protects the
same measurement path. [Task PR #117 checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117/checks)
are the source for final hosted outcomes. Independent review and actual merge
checks are recorded at merge. The separate acceptance PR controls closure and
rotation after verified task delivery.
