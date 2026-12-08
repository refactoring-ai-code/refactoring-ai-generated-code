# F07A-SCAN deterministic security review

[Issue #18](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/18)
runs scanners against a verified copy of the authenticated owner's immutable
V0. It publishes a separate security review result. Security findings retain
the tool and rule or advisory identifier and are ineligible for quality
refactoring. The endpoint never schedules a refactoring job.

## Tools and coverage

| Tool | CI pin | Supported scope | Configuration evidence |
|---|---|---|---|
| Gitleaks | 8.30.1 | Included UTF-8 text with no NUL, under the existing intake limits. | Built-in rules and the tracked [Genesis configuration](../backend/analyzers/security/gitleaks.toml). The synthetic rule detects only an invalid test marker. |
| Semgrep | 1.187.0 | Python and JavaScript/TypeScript files with the supported extensions. The initial rules cover dynamic evaluation, not all SAST categories. | The tracked [local rules](../backend/analyzers/security/semgrep.yml); metrics and the version check are disabled. |
| OSV-Scanner | 2.7.1 | Cargo.lock, package-lock.json, requirements.txt, uv.lock and go.sum when their supported parser reports coverage. No transitive resolution or live repository query. | SHA-256 fingerprints of operator-provided OSV offline archives for the applicable ecosystems. |

An unsupported file is counted outside the corresponding tool's scope. Intake
exclusions are counted separately. A missing executable, unavailable advisory
database, timeout, or unrecognized result has an explicit safe status. A scan
with any non-completed tool or intake exclusions is `INCOMPLETE`, including
when another scanner reports findings. `CLEAN` refers to completed supported
scopes only; the response lists limits and the digest of the scoped inputs.

The runner copies only validated V0 bytes into a private temporary directory.
It uses safe staging names, ignores uploaded scanner settings and passes
neither uploaded source nor dependencies to network services. Gitleaks writes
its temporary report with 100% tool-side masking. Semgrep and OSV JSON are
processed in bounded memory. Raw tool diagnostics, paths and source excerpts
do not enter the public response, log, prompt or PDF. Production tool
installation must be operator-controlled. The stock backend container does
not provision these binaries or an advisory cache.

## Source identity and product surfaces

The analysis binds a SHA-256 of the registered manifest, separate raw-byte
SHA-256 values, and a Git SHA-1 tree ID computed from the verified bytes using
regular-file Git object encodings. ZIP, folder and snippet snapshots acquire a
reproducible tree identity; this does not claim an upstream Git commit. Repeat
analyses get new analysis/run IDs. CIR 1.0.0 Evidence, Artifact, SourceLocation
and Finding records are checked as a closed graph. Semgrep byte offsets are
converted to Unicode-scalar coordinates, with LF and CRLF preserved. Gitleaks
and OSV observations without a verified exact span have an explicit unresolved
location. Product results omit source paths and snippets. Returned evidence
receipts contain the selected references and `[REDACTED]`; their SHA-256
values hash the actual canonical JSON bytes.

- **UI**: The Security scan panel uses the actual product endpoint. The existing
  approval fixture remains separate from live security results.
- **Prompt**: The application builds a bounded local review prompt from safe
  fields. It treats observations as data and does not call a model or provider.
- **Log**: The analyzer emits a safe status, count and masked placeholder at INFO.
- **Report**: The endpoint produces an actual paginated PDF from safe fields.
  This is the security review report rather than the complete F13 project report.

## Run the product path

Enable [authenticated source intake](F03-INPUT.md) and upload a snapshot using
the operator's existing authenticated client. Set `GENESIS_OSV_CACHE` in the
backend to an absolute trusted cache directory with
`osv-scalibr/<ecosystem>/all.zip` under it. Provision the advisory archives
separately using the [OSV offline documentation](https://google.github.io/osv-scanner/usage/offline-mode/).
The single advisory in the CI smoke fixture is for tests only.

Have the operator send an authenticated POST to `/api/security/session-grants`
and give the one-time code to the snapshot owner. The code expires after two
minutes. Enter it and the snapshot version in the Security scan panel. The
browser exchanges the code for a same-origin, host-only, strict, HttpOnly cookie
valid for ten minutes. HTTPS is required except for loopback development.
Permanent bearer credentials are used only by the trusted operator client.
Grant and session state is bounded, single-process and discarded on restart.
For local Vite set the server-only `GENESIS_API_TARGET` when the API is not at
`http://127.0.0.1:8000`. The two browser routes must preserve the public host
and origin through a trusted HTTPS reverse proxy in a remote installation.

## Verification

The Linux scanner setup and basic smoke gate were integrated in
[PR #81](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/81).
The product test module below is also collected by `backend-checks`.
It reports the three real-tool case names and skip count. For local use add the
three pinned executables to PATH and set `GENESIS_SCANNER_SMOKE_DB` to the
test-only offline advisory cache described in [the CI instructions](../.github/scanners/README.md).

```text
uv sync --project backend --locked
uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/language_adapters/security -ra
uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/language_adapters -ra
npm run check
```

The [handoff](../report.md) records observed results and distinguishes local,
hosted and acceptance evidence.


## Java pilot security scope and validation runtime

The pinned local Semgrep rules cover Java source. OSV scans Maven POM direct
dependencies offline and fingerprints the Maven advisory archive in the
receipt. Empty scope, missing archives and incomplete results remain
incomplete. Transitive Maven resolution is outside this offline scope.

Run the full-source API on the trusted Linux Docker host with the approved
sandbox image and authenticated intake policy. Configure the pinned scanner
tools and offline Maven archive, then run scripts/run-validation-api-linux.sh
to serve the API on loopback. Use that runtime for Gate 2. Sandbox guests
keep the existing isolation restrictions, including no Docker socket access.
