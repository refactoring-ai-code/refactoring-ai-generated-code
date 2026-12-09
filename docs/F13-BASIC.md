# F13-BASIC #30 · Evidence comparison and History

The workspace History view uses the existing Explorer session. It lists the
owner's run IDs, source-version IDs, UTC start times and workflow states. A run
details view displays the stored attempts and workflow transitions, measured
values, measurement and evidence IDs, and recorded new findings. Expired runs
retain their History summary while expired report and ZIP payloads stay unavailable.

## HTTP surface

| Method and path | Response |
| --- | --- |
| GET /api/analyses/history | Up to 50 owner runs in descending creation/ID order, with a next offset when another page exists. |
| GET /api/analyses/{analysis_id}/report | Evidence-linked comparison, attempt history, workflow timeline, recorded new findings and the eligible ZIP identifier. |
| GET /api/analyses/{analysis_id}/report.html | Downloadable, escaped HTML rendered from the same run report. |
| GET /api/analyses/{analysis_id}/artifacts/{artifact_id}/download | Existing Gate 2 owner-and-digest-checked ZIP. |

Bearer callers and the same-origin Explorer cookie use the existing input
authentication. History stays under /api/analyses/ so the analysis-scoped
HttpOnly cookie covers it. The service scopes source version, run, approval and
payload to that owner. Ineligible reports return 404 to authenticated callers.
The routes use no-store. The HTML download uses a restrictive Content Security
Policy and contains neither source, attempt feedback text nor raw evidence
payloads. Measurement IDs and opaque evidence IDs appear in both views.

## Comparison

The reporting layer compares two persisted CIR Metric observations only when
each has linked evidence and explicit matching tool, version, configuration,
rule set, logical scope and relevant execution or test-suite fingerprints.
It checks the canonical CIR comparison fingerprint. Missing measurements and
context mismatches have explicit NOT_COMPARABLE reasons and no deltas.
Measured zero remains 0. A zero baseline disables relative percentage change.
Percentage-point difference applies only to comparable percentage values.
A zero measurement denominator has no value.

The Java path uses the recorded Gate 2 selected-rule and coverage observations.
The analyzer's persisted PMD and CPD baseline observations can be displayed even
when no matching after value exists. Full-program complexity and any missing
post-run metric remain unavailable where the current producers lack a pair.
The report reads the combined-validation evidence to surface PMD and CPD new
observation counts and retained security finding IDs. It reads earlier retry
statuses even after a later attempt succeeds. No reporting request performs a
new scan, changes run state or extends artifact retention.

## Verification

Run the focused portable tests with:

```text
uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/validation/test_f13_reporting.py
cd frontend
npm run check
```

The GitHub F06 acceptance suite also exercises the real Java before/after path
using the existing admitted input with a measured PMD finding. It verifies the
same measurement IDs in JSON and HTML, foreign-owner denial, unchanged V0 and
the original ZIP bytes. The existing missing-CPD run checks that unverified
History has no ZIP identifier. See the [delivery report](../report.md) and
[task PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112/checks).
