# F14-GO · Go module analysis and isolated validation

[F14-GO #41](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/41)
implements SRS FR-011, FR-019, FR-053, FR-059, FR-061–062 and NFR-04, NFR-14,
NFR-16–17 in the existing LanguageAdapter, CIR, F06 sandbox, and F11 candidate paths.

Routing uses the closest Go descriptor and verified F03 source hashes. The pinned
helper uses go/parser and go/types on admitted module/component bytes. Local
package imports and calls can resolve across files. Function-value calls, interface
dispatch, unavailable imports, incomplete type graphs and build-constrained files
retain explicit uncertainty. Go byte offsets map to checked Unicode-scalar CIR
ranges. An enclosing go.work is fingerprinted. Cross-module workspace imports are
uncertain. The scoped Go quality rule detects redundant boolean comparisons in
type-checked production files. Semgrep checks admitted Go source and OSV-Scanner
checks all go.mod packages against the offline Go advisory archive. Go source
call analysis is disabled for that manifest-only scan. The sandbox independently
checks the matching go.sum before and after execution.

The sandbox image uses Go 1.26.12 for Linux/amd64 from its official checksummed
archive. The sealed profile fixes github.com/google/uuid v1.6.0 and its
[module checksums](../backend/language_adapters/go/toolchain/go.sum). Image creation
verifies the offline cache. At runtime GOWORK, GOPROXY and external toolchain
downloads are disabled. The guest links immutable compiler-cache entries from the
image before compiling source, keeping temporary writes within the existing
workspace filesystem limit. The existing F06 host and guest enforce the runtime and
input integrity limits.

The build operation invokes go build -p=2 -mod=readonly ./... and go vet -p=2
-mod=readonly -json ./.... The test operation invokes go test -p=2 -mod=readonly
-vet=off -count=1 -json -covermode=count with a coverage profile file. The host
admits terminal events for frozen cases and verifies the exit status and statement
ranges. Module, lock, profile, command, SDK, component, suite, runtime and report
fingerprints bind the measurements. Unsupported module resolution, missing or
unverified SDK, unsafe runtime, skipped cases and missing coverage are explicit.

Build the trusted [helper](../backend/language_adapters/go/helper/main.go) with Go
1.26.12 and set GENESIS_GO_HELPER and GENESIS_GO_ROOT to absolute paths. Reproduce
the sandbox results using the [F06 workflow](../.github/workflows/f06-tests-acceptance.yml)
and the real Go cases. See the [task report](../report.md) for delivery evidence.
