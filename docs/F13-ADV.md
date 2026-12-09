# F13-ADV #31 · Evidence PDF and extended History

History opens owner-scoped report views from the persisted workflow, including
run, project, source version and source revision. The authenticated owner can
reopen reports across browser sessions. Expired runs retain their summary and
lose access to reports and the final ZIP under the existing retention policy.

## HTTP surface

| Method and suffix under /api/analyses/{analysis_id} | Result |
| --- | --- |
| GET /report | Stored comparison, workflow timeline, attempts, findings, ZIP identity and available presentation options. |
| GET /report.html | Downloadable HTML with a restrictive Content Security Policy. |
| GET /report.pdf | Downloadable PDF produced on demand from the same report tables as HTML. |
| POST /report/narrative | Optional evidence summary for the authenticated owner. |
| GET /artifacts/{artifact_id}/download | Completed ZIP with its existing owner, digest and retention checks. |

Both downloadable formats use the stored report projection and shared table
labels and value rendering. N/A, measured zero, relative percent change and
percentage points retain their distinct meanings. Both include run, version,
status, measurement and evidence identifiers, attempts, findings and workflow
transitions. PDF uses standard built-in fonts and needs no additional backend
dependency. PDF failure returns a generic 503. A retry rereads the source
report and regenerates only the PDF. Each download has its own control in
History.

## Optional model selection

No provider is configured by default. An approved deployment can bind an
async selector at FastAPI's app.state.report_selector. The route accepts
one to three unique integer choices from up to 16 verified options. Only
option numbers, fixed measurement labels, units and comparability flags
reach the model. The server renders the numbers, statuses and real evidence
identifiers from its own records. Raw source, credentials, run identifiers,
evidence identifiers, diagnostics and arbitrary model text stay out of this
interface. Malformed model output, timeouts and provider errors return a
generic 503. HTML, PDF, History and ZIP remain available under their usual
access rules. See [ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md)
for the separate authorization and deployment boundaries.

## Verification

Run the focused reporting tests with:

    uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/validation/test_f13_reporting.py

Run the frontend tests and build with npm run check from frontend/. The
real Linux Java acceptance uses test_f12_live_zip.py to verify PDF/HTML
against real Gate 2 measurements, PDF failure and retry with identical
ZIP bytes and digest, and before/after-expiration access across the routes.
The model boundary is exercised with controlled selector responses. Real
model inference and a new provider integration are outside this delivery.

See the [delivery report](../report.md) for revision and verification status.
