# F08-INTEGRATE first approval on immutable V0

[Issue #22](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/22)
connects the Issue Explorer to source-bound analysis and its first approval. The
implementation covers FR-017 and FR-023 through FR-026. The API exchanges CIR 1.0.0
records and preserves the distinction between observed findings and verified
test outcomes.

## Operator and browser flow

1. Use the [authenticated intake](F03-INPUT.md) to upload source and record the
   current dynamic-execution decision. Keep the returned version ID. The sealed
   Inventory pilot profile requires its original POM and fixed test bytes at
   the expected paths. Only the supplied Java source varies between uploads.
2. On the trusted Linux worker, open the same SQLite store as the intake API.
   Install checksum-pinned PMD/CPD and build the accepted sandbox image from
   [F06-TESTS](F06-TESTS.md). Run the analysis using the owning actor ID and
   the actual version ID returned by intake.

   ```text
   uv sync --project backend --locked
   uv run --project backend --locked python -m backend.analyzers.quality.distribution
   uv run --project backend --locked python -m backend.api.issue_analysis \
     "$ACTOR_ID" "$VERSION_ID" \
     --sandbox-image "$GENESIS_SANDBOX_IMAGE_ID" \
     --consent-version "$GENESIS_SANDBOX_CONSENT_VERSION"
   ```

3. Have the operator obtain a single-use grant with the existing authenticated
   POST to /api/security/session-grants. Open the live workspace with the
   generated analysis ID and grant. The browser exchanges the grant on the
   same origin. The session cookies are HttpOnly, host-only and SameSite
   Strict. Permanent bearer credentials stay with the operator client.
4. Inspect verified V0 source ranges in Monaco, including each location in a
   duplication group. Choose eligible findings and confirm. Reloading the
   analysis shows the saved selection and server-generated approval reference.
   Fixture mode continues to show its synthetic workspace and local preview.

The development Compose stack verifies the packaged API and Vite proxy. A
trusted worker provisions the pilot image and tools separately. Run the browser
and API through the existing trusted HTTPS setup, or run both on the host for
loopback HTTP development. Publishing a source analysis does not start provider
work. Other source profiles can display available analysis and stay blocked
when the accepted sandbox suite cannot run on their uploaded V0.

## API and evidence

| Route | Runtime behavior |
|---|---|
| GET /api/analyses/{analysis_id}/findings | Owner-bound ResultEnvelope. The bundle identifies the real project, version, analysis, run, Git tree and manifest SHA-256. It includes findings, linked evidence, the observed sandbox baseline and the saved selection when present. |
| GET /api/analyses/{analysis_id}/files/{file_id} | Verified bytes for a referenced quality source location, available only to the snapshot owner. Responses disable caching and MIME sniffing. |
| POST /api/analyses/{analysis_id}/issue-selections | Strict IssueSelection body and Idempotency-Key header. The server returns the saved IssueSelection in a ResultEnvelope or a safe ErrorEnvelope. |

The [approved API contract](contracts/openapi-1.0.0.json) defines the two
selection operations and their CIR schemas. The API reconstructs scope from
the owning run and V0 metadata, verifies immutable bytes and the Git tree,
and checks the sandbox receipt against the stored analysis, source inventory
fingerprint, environment, sealed suite manifest and deterministic evidence.
A passing baseline requires all observed cases to pass with zero failures or
skips. A failed run or missing consent blocks approval. Unsupported profiles
and unavailable runtime evidence stay unverified.

Only open and eligible quality findings with current, verified source
locations can be selected. Gate 1 rejects security and baseline categories,
unknown or stale references, protected inputs, wrong owners and mismatched
fingerprints. The separate [security review](F07A-SCAN.md) still publishes
masked findings under its own analysis scope. Its identifiers do not travel
into a quality approval. Quality report bytes can contain source excerpts
and remain inside the restricted analyzer cache. The API transmits only
their CIR metadata and grants source reads to the V0 owner.

The proposal identifies the reviewed findings and baseline tests. The server
derives typed selection and approval IDs, UTC audit times and SHA-256 hashes
over RFC 8785 bytes for each complete Finding and the sorted scope/snapshots
record. Migration 0003 adds the immutable analysis and selection tables. The
Gate 1 approval, its workflow transition, audit event and selection are
written within one SQLite transaction. Identical requests with the same key
return the original selection even when submitted concurrently. A changed
proposal under that key conflicts. No denied request writes a selection,
approval or job. Retention cleanup removes the analysis and selection payloads
with the expired V0 and retains workflow audit metadata.

## Reproduce the real path

Use Python 3.13.17, the locked backend, a Java 21 runtime and the accepted local
Linux Docker image. The existing F06 CI job discovers this module under
tests/validation after building the sandbox image.

```sh
docker build --tag genesis-sandbox:f08-integration infrastructure/sandbox
export GENESIS_TEST_SANDBOX_IMAGE_ID="$(docker image inspect \
  --format '{{.Id}}' genesis-sandbox:f08-integration)"
uv run --project backend --locked python -m pytest -c backend/pyproject.toml \
  --rootdir . tests/validation/test_f08_issue_selection.py -v
```

The integration test uploads a separate Inventory variant with a real PMD
finding, observes all 11 frozen JUnit cases pass in the isolated worker, verifies
source identity and persists the selection. It checks owner access, foreign
finding references, changed fingerprints, concurrent and sequential replay,
and one SQLite selection/approval with no jobs. Additional uploaded variants
exercise a real failing suite and denied dynamic-execution consent. The
[delivery report](../report.md) records test execution and GitHub evidence.
