# F14-CPP · Clang adapter delivery

[F14-CPP #42](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/42)
is part of [work package #7](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/7).
İsmail Çevik (@ismail-cevik), rotation index 3, delivers from `feature/42-f14-cpp`.
The handoff baseline is `bf85f335f77fd95f8f5d9b00d90de50ca6daf926`.
[Scope PR #131](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/131)
added the twelve shared integration paths and set the delivery baseline to
`dc3831d568fe744d25e38d5210b39a004d862ed9`.

The hard prerequisites [#11](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/11),
[#16](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/16) and
[#26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/26) are closed as
completed, match the native blocked-by links and are recorded in the acceptance ledger.
The pinned [F14-GO delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/8a363660bee61ae44d067013649fc71c36839f83/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/8a363660bee61ae44d067013649fc71c36839f83/docs/F14-GO.md)
record PR #129 and its acceptance in PR #130. The Go PR and main Linux runs each
recorded 78 tests with zero skips. GitHub recorded zero submitted reviews on PR #129.

| Criterion | Delivery and evidence |
| --- | --- |
| A1 · Clang observations | F06 runs pinned Clang against verified snapshot bytes and a portable compilation database. The real CMake fixture exercises a local include, a call to one of two overloads, and a byte-to-Unicode-scalar range after a non-ASCII comment in CRLF input. Hosted result pending. |
| A2 · Tool versions and measurements | The Linux image checks the Debian package SHA-256 pins for Clang, clang-tidy, CMake/CTest, LLVM coverage and zlib. The sealed profile checks the generated compile context, runs CTest and records scoped LLVM source-line coverage. Hosted result pending. |
| A3 · Missing context | Missing databases, unsafe flags, missing headers, syntax errors and missing tools produce explicit unverified results. No unmeasured coverage is presented as zero coverage. |
| A4 · Source-bound behavioral comparison | The F11 scenarios use the same frozen CTest suite and compare actual target-rule, Semgrep, Gitleaks and offline OSV observations. The expected outcomes are APPLICABLE for the behavior-preserving patch and REJECTED for the regression. Hosted result pending. |
| A5 · Compatibility | The F06 workflow requires the existing Java, .NET and Go case counts, eight new C++ acceptance cases, and zero skips. Backend, application stack and governance checks are also required. Hosted result pending. |

## Local verification

Windows, Python 3.13.5. Python syntax parsing and `git diff --check` passed.
The repository hygiene script and the Java pilot V0 and fixed-test integrity script
passed. The governance suite ran 91 tests. The two symbolic-link tests returned
WinError 1314 on Windows. Linux governance is required on GitHub. Docker-based
F06 execution is NOT_RUN locally. Hosted F06 must verify the C++ cases and the full
existing suite. Ruff passed across the language adapters, analyzers, sandbox and
candidate validation. Focused pytest passed 17 tests, with eight real Linux cases
deselected and zero skips. The Windows test interpreter used SQLAlchemy 2.1.9's
pure-Python implementation because Windows Application Control rejected its DLL. All six non-real Go/
.NET regression tests also passed. The Windows backend suite passed 40 of 41 tests.
The unchanged ZIP intake fixture normalized its backslash before the API received it,
so that one Windows case expected 422 and received 201. The Linux backend suite remains
required for the task PR.

ConanCenter's offline advisory archive was unavailable. The fixture links Debian
13 zlib, records the exact Debian source package in SPDX, and uses the Debian
offline advisory archive with release-qualified matching. Projects with unavailable
dependency inventory retain incomplete security status.

[Task PR #132](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/132) requests independent review from @tahaugurtoyran.
The [first hosted run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49654316163/job/152935333275)
stopped at sandbox image setup because the APT index lacked the pinned zlib release.
The image now fetches the same Debian package artifacts from the official archive
using their published SHA-256 values. The [next Linux run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49655007484/job/152937844638)
built the image and verified the Clang symbol/overload/range, missing header,
invalid syntax and pinned Semgrep scenarios. Four dynamic cases reported incomplete
build evidence. The guest now preserves the generated compilation context on
failure to distinguish a compiler identity or compiler-flag mismatch. The
[diagnostic run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49657499487/job/152946825653)
identified CMake 3.31's generated module map response file. The sealed C++20
profile now disables module scanning because the program uses ordinary headers.
The compilation database continues to reject response files. The
[next Linux run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49658509263/job/152950422215)
verified build, CTest, coverage and skipped-case handling. Both candidates produced
their expected behavior outcomes and improved quality. Dependency security was
incomplete for both candidates. The pinned matcher opens the base Debian cache.
The workflow and evidence fingerprint now use that archive, and the SPDX PURL
continues to match Debian 13. Follow-up verification is pending.
See the [technical report](docs/F14-CPP.md).
Acceptance and any handoff follow the verified task merge and separate acceptance PR.
