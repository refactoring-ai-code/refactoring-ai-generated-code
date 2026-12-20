# F14-MIX · Component evidence in mixed repositories

[F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/34)
covers FR-051–053, FR-061 and NFR-14. The Issue Explorer shows the recorded adapter,
toolchain, capability status and related test or coverage observations by component.
A measurement can appear only with a matching capability evidence reference. An
unavailable capability retains its reason. Missing coverage has no numeric value.

The findings API retains validated component declarations and the records they
reference. It also keeps unresolved dependency observations and their supporting
references. The Java sandbox can characterize or test the selected pilot component
inside a larger verified snapshot. The exact pilot project, source and test seals
still apply. The worker verifies the whole snapshot before and after the run and
binds the execution receipt to the selected files. This component-scoped receipt
cannot serve as a full mixed-snapshot approval at Gate 1. Python's worker also
sends only its routed sources and same-component resources to the sandbox. Its
coverage and execution receipt refer to that component's files.

The React view references a Python service over HTTP. The fixtures also document
an unresolved HTTP schema between .NET and Go and an unresolved native ABI
between Go and C++. Separate tests use the established Java, Python, JavaScript,
TypeScript, C#, Go and C++ sandbox profiles. Each checks the component identity,
frozen suite, outcome, zero skips, tool versions and the scope of measured
coverage. The fixture HTTP and ABI boundaries carry no claim of equivalence.

See the [delivery report](../report.md) for verification status and
[synthetic fixture notes](../tests/e2e/fixtures/f14-mix/README.md) for the setup.
