# F14-GO · Go adapter delivery

[F14-GO #41](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/41)
belongs to [work package #7](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/7).
Alperen Enes Yaman (@Yaman-A-E), rotation 2, branch feature/41-f14-go.
The handoff baseline is 19ca57c16fe84a70537ce3d81f12a052ffdee3c6.
Registry-only [PR #127](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/127)
and [PR #128](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/128)
registered the shared paths. The delivery baseline is 85e7bca3fe7a63a51f73ae3ab33aae8e0d71a700.
[Task PR #129](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/129).

The three hard prerequisites are [#11](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/52),
[#16](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/74) and
[#26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102).
They are closed as completed and verified in the ledger. The preceding
[C# delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/6a902d51e70fad8b32875edba78c25e495262832/report.md)
and [acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/125)
were verified. The preceding PR and main Linux jobs each passed 71 F06 cases with zero skips.

| Criterion | Implementation and evidence |
| --- | --- |
| Module/component symbols, calls, dependencies and ranges | The trusted Go helper parses verified V0 bytes and type-checks module-local packages. A real Windows helper test resolved a local import and call, verified the UTF-8 range and reported a function-value call as uncertain. |
| Build, vet, tests and coverage provenance | The Linux Docker image built with checksum-verified Go 1.26.12 and go mod verify passed for the sealed fixture. F06 runs real build, vet, test and statement coverage. Hosted execution is pending. |
| Passing and behavioral-regression candidates | Two F06 cases exercise the existing authorization, independent F11 candidate pipeline, scanner comparison and frozen Go suite. Hosted decisions are pending. |
| Protected inputs and unavailable states | Focused cases cover missing SDK/helper, absent module or lock, offline-profile mismatch and unavailable sandbox. A hosted skip fixture requires unverified behavior and unmeasured coverage. V0, go.mod/go.sum and the frozen tests are checked for both candidates. |
| Other adapters | The ordinary backend and complete F06 suites cover earlier adapters and the Go integration. Hosted execution is pending. |

## Local verification

The pinned Windows Go helper built with Go 1.26.12. On Windows with Python
3.13.17, the focused Go adapter, routing, Go sandbox preflight and F11 candidate
selection passed 23 tests, with five real Linux tests deselected and zero skipped.
The project Ruff checks, documentation links, repository-hygiene checks, Java
pilot V0 and frozen suite integrity, and git diff --check passed. The 91
governance tests passed in Ubuntu WSL. Two existing Windows symlink tests had
returned WinError 1314 before the Linux rerun.

The [first hosted F06 run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49611190430)
stopped before sandbox verification when Maven Central returned HTTP 429. In the
local Linux sandbox, a cold Go test exhausted space while compiling net. The
image now precompiles a trusted cache; the guest links its immutable entries and
writes new artifacts within the existing workspace filesystem limit.

The static quality rule measures redundant boolean comparisons in type-checked Go
production files. The F11 gate compares the selected finding on a sealed derivative.
Real go vet runs in the separate sandbox build operation. See the
[technical report](docs/F14-GO.md). Hosted verification on the final head and actual
merge, then a separate acceptance PR, precede rotation and handoff.
