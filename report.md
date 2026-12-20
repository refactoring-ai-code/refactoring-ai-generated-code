# F14-MIX · Mixed-language integration delivery

[F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/34)
is assigned to Taha Uğur Toyran (@tahaugurtoyran), rotation index 4.
The task branch is feature/34-f14-mix. The handoff baseline was
b2b7baa791dcf5c25b2c37f6c4da6da1233efda3. The approved implementation baseline is
2f6bc0ee741a290229c48e363e99bd022fb98e13 after
[scope PR #135](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/135)
and [scope PR #136](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/136).

Prerequisites #32, #33, #40, #41 and #42 have trusted acceptance records. The
[F14-CPP delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/23079e448bebfc9afa2935a7b84053b0b374d36f/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/23079e448bebfc9afa2935a7b84053b0b374d36f/docs/F14-CPP.md)
pin the immediate predecessor. Its [PR F06 run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49659808159)
and [main F06 run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49662618129)
recorded 87 tests with zero skips.

| Criterion | Evidence expected on the task PR |
| --- | --- |
| Seven adapters | The backend suite routes one mixed manifest and runs its analyzer through the registered adapters. It checks the actual Java, Python and JS/TS parser evidence and retains the C++ context limitation. The F06 matrix exercises all seven sandbox profiles. |
| Separate toolchains, tests and coverage | The F06 matrix asserts matching component IDs and suite identities, actual tool versions, passing outcomes, zero skips, and distinct test and coverage evidence. |
| Honest React/TS + Python and native boundaries | The React HTTP reference and native HTTP/ABI observations remain unresolved. The Explorer retains explicit unavailable states and dependency uncertainty. |
| Guarded behavior claims | Java and Python receipts cover only the selected component files. The Explorer links metrics through component evidence and reports the limits of cross-component behavior. |

## Local verification and hosted checks

On Windows, the frontend check passed the contract fixture check, 71 tests and
the production build. The local Node version was 24.22.0; hosted CI pins 24.22.2.
Ruff, documentation and repository hygiene checks passed. With Python 3.13.17,
the focused backend command passed 4 tests and deselected 8 hosted cases.
After installing verified Java, Maven and PMD, the full Windows adapter command
reported 154 passed, seven failures and two setup errors in scanner, Roslyn,
Go and symbolic-link cases. The hosted backend check supplies those tools.
The governance
suite requires Linux for two symbolic-link cases that encounter WinError 1314
on this Windows host. Full F06 requires the hosted Linux image. GitHub checks
on the task PR and its main merge provide the final test and integrity evidence.

The change preserves the approved source fixture bytes, original frozen
manifests and acceptance records. See the [technical report](docs/F14-MIX.md)
for evidence semantics. Task delivery awaits acceptance.
