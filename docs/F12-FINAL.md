# F12-FINAL #29 · Combined validation and final ZIP

The server reads Gate 1 and F11's recorded attempts from the same SQLite store.
The uploaded source, selected findings, current attempt for each job, individual
validation and patch digest determine the review snapshot. The browser fixture's
selection does not grant approval to the server.

## HTTP contract

The [authenticated intake policy](F03-INPUT.md) applies to this surface. The
calls use the actor from the operator bearer credential or same-origin browser
session. Browser reads use the existing Explorer header. Requests and results
use the independently versioned F12 API format `1.0.0` and CIR 1.0.0 Scope
and ValidationResult types. The published CIR schema has no changes.

| Method and route | Behavior |
| --- | --- |
| GET /api/analyses/{analysis_id}/patch-approval | Returns the scope, snapshot ID, persisted state and server-eligible choices, or the current approval receipt. |
| POST /api/analyses/{analysis_id}/patch-approval | Requires Idempotency-Key and a JSON body with schema_version, scope, snapshot_id and a nonempty selected array. Each item supplies patch_id, job_id, attempt_id and diff_sha256 from the current snapshot. |
| GET /api/analyses/{analysis_id}/artifacts/{artifact_id}/download | Returns the digest-matched final ZIP for the authenticated owner of the completed analysis. The result carries the artifact_id and a matching ETag. |

Conflicting IDs, a stale snapshot or a body changed under the recorded
idempotency key return 409. Unowned analyses and unavailable archives return
404 when the request has an authenticated identity. An identical concurrent
submission receives HTTP 202 while the original claim is active. An identical
replay returns the original final or failed receipt. A retry after a worker
interruption can take over an expired claim.

## Verification and storage

F12 rechecks the canonical diff bytes and each original and resulting file
hash. It applies nonoverlapping edits in V0 line coordinates. An overlap
returns MERGE_CONFLICT. A fresh isolated workspace reruns Java build and the
sealed regression, coverage, PMD and CPD, and the existing security scanners.
It records COMBINED evidence against the resulting manifest. A build failure,
observed regression, new risk or insufficient evidence withholds the ZIP.
The packaged ZIP contains the original file inventory with only the approved
edits. V0 and frozen tests are verified before and after validation.
Quality remeasurement uses the recorded baseline scan scope. If the original
Java analysis included the frozen test, both quality scans read that test
while the patch policy continues to protect it.

One feature-owned SQLite table, `genesis_patch_finalizations`, is added on
startup in the full source runtime. It stores the request digest, lease,
redacted proof and final ZIP under the existing Gate 1 retention boundary.
The workflow audit stores the approval and UTC transitions. Expiry removes
the payload through the existing selection cascade.

Use the locked backend from the repository on the trusted Linux worker with
the configured intake policy, accepted sandbox image ID, installed PMD/CPD
distribution, and applicable F07A scanner tools and advisory archives. The
pilot accepts the editable uploaded source path
`src/main/java/org/genesis/pilot/Inventory.java` with the sealed POM and fixed test.
The server also accepts the sealed POM at `pom.xml`. The sandbox maps these
upload paths to its internal inventory and checks the same protected hashes.
The development Compose API image can serve the existing intake and Gate 1
routes. Gate 2 in that image returns HTTP 503 because the image omits the
validation worker and its dependencies.

## Current verification limit

The maintenance change in [PR #109](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/109)
covers Java with the pinned Semgrep rules and Maven direct dependencies with
offline OSV. The real scanner acceptance test covers the sealed Java files
and POM. The full API can be started on the trusted Linux host with the
repository launcher described in [F07A-SCAN](F07A-SCAN.md).

Real PMD and CPD returned zero observations on the unchanged sealed V0.
The HTTP acceptance test uses real Java and security scans and controlled
static quality evidence to exercise publication, denial, replay and owner-only
download. The additional pinned acceptance input has one real PMD unused-local finding and exercises the authenticated Gate 1 and final ZIP path using real tools. Its test-scoped pin preserves the original protected Java pilot.
The Linux regression test still exercises the actual sandbox and frozen suite.

See the [delivery report](../report.md) for test results and the review state.
