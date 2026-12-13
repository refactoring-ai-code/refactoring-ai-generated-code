# F14-JSTS #33 delivery report

- Owner Burkay Çakar (@cakarburkayy), rotation index 0. Canonical repository ID
  `1391020028`. Local branch `feature/33-f14-jsts` from
  `6d4822b8a7a4e5d70e2bdc759f442649267081d5`. [Issue #33](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/33).
- Native prerequisites [#14 F04-JAVA](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/67) and
  [#30 F13-BASIC](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112) are closed/completed and have trusted acceptance records.
- F14-PY predecessor [task PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117),
  [pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/95debab868ee3f1dc0662a7f299c01c0d7aee82c/report.md),
  [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/95debab868ee3f1dc0662a7f299c01c0d7aee82c/docs/F14-PY.md),
  and [acceptance PR #118](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/118).
  Both final F06 runs passed 57 tests with zero skips after a bounded Maven 429 retry.

## Implementation and results

| Criterion | Evidence |
| --- | --- |
| Real JavaScript and TypeScript parsing | The production router and CIR entry dispatch to the new adapters. The real TypeScript Compiler API checks both fixtures, with separate parse, symbols, and import evidence. Invalid syntax, absent Node and uncertain or foreign-package imports have explicit statuses. |
| ESLint and TypeScript | The versioned package lock binds ESLint and its TS parser. A fixed no-debugger finding is observed in each language and remains ineligible for patching. The pinned guest typechecked the TypeScript fixture with no diagnostics. |
| Tests and coverage | The bounded Docker guest ran two passing Vitest cases and measured two of two executable lines for each language using V8. The JavaScript failure returned one failed case with guest exit 20. The TypeScript skip retained one skipped case. The host keeps missing or unverified coverage unavailable. |
| Workspace and lockfile | The isolated worker verifies owner, consent, manifest, routed package, matching lockfile and sealed case IDs. The guest receives only the component inventory and protects its source, tests and lock against mutation. Scope leakage and absent tool/report paths are tested. |

## Local verification

- Windows Python 3.13.17 and Node.js 26.13.1. The locked portable adapter,
  Java/Python, coordinate, routing, and evidence package passed 39 selected
  tests with zero skips. Eight cases were outside this selection, including
  Linux worker cases and a Monaco check. OpenJDK 21.0.13.1 and Maven 3.9.11
  executed the real Java adapter.
- Docker Engine 29.6.2 built the `jsts` target with Node.js 24.22.2.
  The four fixture runs used the shipped guest with the existing isolation
  and resource options. The positive JS and TS runs each recorded Vitest
  5.1.0 with two passed cases and V8 5.1.0 with two covered lines of two.
  Type checking passed in both TypeScript guest runs.
- The Linux container backend suite passed 41 tests with zero skips. The
  corresponding Windows suite passed 40 and failed the existing ZIP test
  whose fixture writer normalizes backslashes on that platform.
- Linux governance passed 91 tests with zero skips.
- Local Ruff, repository hygiene, documentation, diff and sealed pilot
  integrity checks passed. See the [technical report](docs/F14-JSTS.md).

## Publication state

[Scope PR #119](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/119)
merged on main and passed the applicable main checks.
[Task PR #120](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120)
publishes this implementation. Review and [GitHub checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120/checks)
record the final verification. Acceptance and rotation follow the verified task merge.
The supported dynamic component profile requires a self-contained npm lock.
Mixed-language acceptance, external workspace resolution, and ECMAScript
safe patching remain outside this delivery.
