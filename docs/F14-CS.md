# F14-CS · C# / Roslyn

[Issue #40](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/40) implements the C# portion of FR-011, FR-019 and FR-058. Per-component evidence supports FR-053 and FR-061–062. The adapter participates in the existing router, snapshot analysis, sandbox and candidate validation entry points.

## Source analysis

The trusted helper builds with SDK 10.0.405 and runs on runtime 10.0.16. It uses the SDK's Roslyn assemblies and observes one routed C# component at a time. It parses C# 14 text, then binds declarations, calls, reads, writes, imports and inheritance with a Roslyn semantic model containing in-component source and framework metadata. It excludes MSBuild evaluation, package assemblies, source generators and runtime execution. A reference that lacks a verified source declaration retains its reason and carries no target. Unresolved overloads, dynamic dispatch, missing references and framework or external references remain distinct where Roslyn provides that distinction.

Roslyn's 1-based UTF-16 range endpoints are converted against verified source bytes to 1-based CIR Unicode-scalar positions with an exclusive end. Invalid encodings and line terminators with incompatible coordinate semantics produce an unavailable observation. The source-analysis suite checks CRLF and an astral character before the measured method.

The quality profile measures three compiler warnings on production sources within the routed component: CS0162 (unreachable code), CS0168 (unused declaration) and CS0219 (unused assignment). Semantic errors or invalid ranges leave quality unmeasured. The CIR metric identifies the profile, tool version, environment and source inventory. Candidate quality compares the exact selected warning and counts any new warnings under the same provenance.

## Isolated .NET evidence

The supported execution profile is deliberately bounded to the checked-in net10.0 test project and exact NuGet lock. It accepts a routed component with its frozen `tests/` inventory and `src/` files, and stages only those files, the matching project and its lock. The approved Linux worker runs with its existing memory, CPU, process and time limits, network disabled, read-only image, and no host mounts. The host and guest verify a bounded 256 file-descriptor ceiling for the trusted C# operation. The other profiles use 128. The image installs a checksum-verified SDK and restores the public, pinned NuGet dependencies at image build time. Workloads use locked offline restore in the guest. The patched .NET runtime places its mutex files in a private XDG runtime directory on the guest’s existing tmpfs. The sandbox supervisor verifies staged hashes before and after each command.

The build operation emits its own receipt. The test operation runs the sealed xUnit suite through Microsoft.NET.Test.Sdk 18.0.1 and records checked TRX evidence. Coverlet 6.0.4 instruments the combined fixture assembly and excludes frozen test files and the Test SDK’s generated entry point, emitting Cobertura line evidence limited to the admitted production paths. The worker requires matching case identities, counters, tool and guest exit states, source paths and line ranges. Unavailable SDK, unsupported lock, failed offline restore, missing or skipped cases, missing/invalid coverage and unsafe execution cannot supply a passing measurement. Tool, framework, project, lock, configuration, component, suite, command, guest report and execution environment fingerprints are retained. Coverage percentages are absent if their inputs were unmeasured.

Candidate validation applies a permitted diff to a derivative of sealed V0, keeping the frozen tests and package inputs identical. It checks candidate build, V0/test execution, candidate/test execution, comparable line coverage, Roslyn quality and the existing security gate independently. The shared gate now stages C# for Semgrep and the exact NuGet lock for offline OSV. F06 retrieves and fingerprints the official NuGet advisory archive separately from the guest. Static and baseline test capabilities do not assert `safe_patch`. The task's positive and negative paths are defined in [the C# sandbox acceptance tests](../tests/validation/test_sandbox_csharp.py).

## Reproduce

Build the trusted helper in `backend/language_adapters/csharp/helper` with `dotnet build -c Release`. Install the pinned SDK on the host used for static analysis, or set the operator-provisioned `GENESIS_CSHARP_DOTNET` and `GENESIS_CSHARP_HELPER_DLL`. Run `tests/language_adapters/test_csharp_adapter.py` using the locked backend environment and `backend/pyproject.toml`. For dynamic tests use the Linux [F06 acceptance workflow](../.github/workflows/f06-tests-acceptance.yml) and its approved immutable image ID. See the [delivery report](../report.md) for current verification status.

[Microsoft .NET 10 release metadata](https://dotnetcli.blob.core.windows.net/dotnet/release-metadata/10.0/releases.json) records the pinned SDK version and archive hashes.

[.NET named mutex behavior on Unix](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/11/named-mutexes-unix-default-scope) describes the runtime directory change.
