# F14-CPP · Clang and isolated native validation

[F14-CPP #42](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/42)
implements SRS FR-008, FR-011, FR-018–019, FR-022, FR-034–035, FR-053 and
FR-060–062 under the existing CIR 1.0.0 and F06/F11 contracts.

The adapter reads `compile_commands.json` beside the component's
`CMakeLists.txt`, where F03 admits it. Export a real CMake compilation database
with `CMAKE_EXPORT_COMPILE_COMMANDS=ON` and record the project-relative
compiler, working directory, translation unit and compiler flags in the portable
copy. The parser accepts Clang, one explicit C++ standard and a bounded list of
include, macro, warning and optimization options. It rejects path traversal,
absolute paths, response files and compiler extensions. Compilation database text
is never handed to a shell.

The F06 runtime sends only verified source bytes and its own command to the
trusted image. Clang supplies syntax, declaration and overload observations,
concrete call targets and project header dependencies. The adapter converts
Clang byte offsets to exclusive Unicode-scalar ranges on the original bytes.
Unresolved calls and dependent template contexts remain explicit. Conditional
branches and macros are observed only in the recorded compilation context.
A header without a language designation may support include resolution without
becoming a separately routed C++ file.

The sealed Linux/amd64 execution profile uses Clang and LLVM 19.1.7, CMake and
CTest 3.31.6, Ninja 1.12.1, and Debian 13 zlib. The
[package checksums](../backend/language_adapters/cpp/toolchain/debian-amd64.sha256)
fix the primary toolchain and linked dependency. CMake configures offline and
the worker compares its generated compile flags against the recorded flags
before building. The sealed profile uses C++20 translation units and headers,
with CMake module scanning disabled. The F06 parameter limits apply to analysis,
build and test.
CTest cases must match the frozen suite and their observed statuses must match
process exit. LLVM source-line coverage is reported only for the full admitted
production scope. Missing data and skipped cases remain unverified.

The quality comparison uses clang-tidy's `readability-simplify-boolean-expr` on
the same compilation context before and after a patch. Semgrep and Gitleaks
scan the admitted sources. OSV-Scanner uses the pinned Debian source-package
identity in the profile SPDX manifest. The matcher reads the base Debian offline
archive and filters advisories for the Debian 13 release encoded in the PURL. The security gate keeps incomplete scans explicit. F11 preserves the
original V0 bytes, the frozen tests and the profile inputs and returns separate
behavior, quality, coverage and security decisions.

The real cases in [F06 Linux acceptance](../.github/workflows/f06-tests-acceptance.yml)
exercise the [CMake project](../tests/validation/fixtures/f14-cpp/CMakeLists.txt)
using the approved image. Local and hosted results are recorded in the
[delivery report](../report.md).
