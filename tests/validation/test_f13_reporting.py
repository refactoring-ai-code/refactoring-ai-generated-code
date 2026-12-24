"""Reporting contract checks without requiring a local Java sandbox."""

import asyncio
from html import escape

import pytest
import test_f08_issue_selection
from test_f08_issue_selection import ACTOR, browser_session, upload

from backend.analyzers.security.snapshot import snapshot_scope
from backend.app.main import app
from backend.core.schemas.models import Evidence, Metric, Scope
from backend.core.schemas.validation import metric_comparison_key
from backend.core.workflow import Mutation, Workflow, utc_now
from backend.refactoring.retry.ledger import RetryLedger, _history
from backend.reporting import narrative as narrative_service
from backend.reporting.comparison import comparison_row
from backend.reporting.narrative import NarrativeUnavailable, narrative
from backend.reporting.pdf import pdf_report
from backend.reporting.routes import html_report
from backend.storage.database import state_write
from backend.storage.state_schema import attempts

gate_api = test_f08_issue_selection.gate_api

_DIGEST = "a" * 64
_SCOPE = Scope(
    project_id="project:test", version_id="version:test", analysis_id="analysis:test",
    run_id="run:test", source_revision="a" * 40, baseline_sha256=_DIGEST,
)


def _reading(phase, value, *, unit="PERCENT", scope_digest=_DIGEST, denominator=100):
    identity = {
        "schema_version": "1.0.0", "scope": _SCOPE, "subject_sha256": _DIGEST,
        "recorded_at": "2026-12-09T12:00:00.000000Z",
    }
    tool = {
        "tool_id": "jacoco", "version": "1.0", "version_reason": None,
        "config_sha256": _DIGEST, "config_reason": None,
    }
    proof = Evidence(
        **identity, id=f"evidence:{phase}", kind="Evidence", producer_kind="DETERMINISTIC_TOOL",
        actor_id=None, tool=tool, rule_id=None, model=None, artifact_id=f"artifact:{phase}",
        location_ids=[], symbol_ids=[], verification="VERIFIED",
        confidence={"value": None, "reason": "Deterministic measurement"},
        redaction="NO_SENSITIVE_CONTENT",
    )
    fields = {
        "name": "business_logic_line_coverage", "unit": unit, "currency_code": None,
        "direction": "HIGHER_IS_BETTER",
        "comparison": {
            "tool": tool, "rule_set_version": "line-coverage-v1", "rule_set_reason": None,
            "measurement_scope_sha256": scope_digest, "environment_sha256": _DIGEST,
            "environment_reason": None, "test_suite_sha256": _DIGEST, "test_suite_state": "KNOWN",
        },
    }
    metric = Metric(
        **identity, **fields, id=f"metric:{phase}", kind="Metric", phase=phase,
        value=value, measurement="MEASURED" if value is not None else "UNAVAILABLE",
        reason=None if value is not None else "No eligible lines",
        comparison_key=metric_comparison_key(fields), population="NONE",
        denominator=denominator, attempt_ids=[], evidence_ids=[proof.id],
    )
    return metric, proof


@pytest.mark.parametrize("before_value, after_value, percent, points", [
    (50, 75, 50, 25),
    (0, 5, None, 5),
    (10, 0, -100, -10),
])
def test_relative_change_and_percentage_points(before_value, after_value, percent, points):
    before, left = _reading("BASELINE", before_value)
    after, right = _reading("CANDIDATE", after_value)
    row = comparison_row(before.name, before, after, {left.id: left, right.id: right})
    assert row["status"] == "COMPARABLE"
    assert row["percent_change"] == percent
    assert row["percentage_points"] == points
    assert row["before"]["value"] == before_value
    assert row["after"]["value"] == after_value
    assert row["before"]["evidence_ids"] == [left.id]
    assert row["after"]["evidence_ids"] == [right.id]


def test_scope_mismatch_and_missing_evidence_do_not_generate_deltas():
    before, left = _reading("BASELINE", 0)
    after, right = _reading("CANDIDATE", 5, scope_digest="b" * 64)
    row = comparison_row(before.name, before, after, {left.id: left, right.id: right})
    assert row["reason"] == "CONTEXT_MISMATCH"
    assert row["percent_change"] is row["percentage_points"] is None
    without_proof = comparison_row(before.name, before, after, {left.id: left})
    assert without_proof["after"]["value"] is None
    assert without_proof["after"]["measurement"] == "EVIDENCE_UNAVAILABLE"
    missing = comparison_row(before.name, before, None, {left.id: left})
    assert missing["before"]["value"] == 0
    assert missing["after"]["measurement"] == "MISSING"


def test_zero_measurement_denominator_is_distinct_from_measured_zero():
    before, left = _reading("BASELINE", None, denominator=0)
    after, right = _reading("CANDIDATE", 0)
    row = comparison_row(before.name, before, after, {left.id: left, right.id: right})
    assert row["reason"] == "ZERO_MEASUREMENT_DENOMINATOR"
    assert row["before"]["value"] is None
    assert row["after"]["value"] == 0


def test_history_reports_only_owned_active_runs_and_escapes_html(gate_api):
    client, owner, other = gate_api
    source = b'public class Report { String marker = "PRIVATE-REPORT-CONTENT"; }\n'
    uploaded, files = upload(client, owner, "report", source)
    store = app.state.input_service.snapshots
    scope = snapshot_scope(store.describe(ACTOR, uploaded["version_id"]), files)
    Workflow(store.engine).create_run(scope, Mutation(ACTOR, "start-report-test"))
    RetryLedger(store.engine)
    with state_write(store.engine) as db:
        for number, stage in enumerate(("REJECTED", "APPLICABLE"), start=1):
            attempt_id = f"attempt:report-{number}"
            db.execute(attempts.insert().values(
                id=attempt_id, run_id=scope.run_id, actor_id=ACTOR, created_at=utc_now(),
            ))
            db.execute(_history.insert().values(
                id=attempt_id, run_id=scope.run_id,
                finding_id="finding:report", job_id="job:report",
                input_sha256=_DIGEST, number=number, stage=stage, consumed=True,
                feedback={"provider_message": "PRIVATE-REPORT-CONTENT"},
                transport=[], retry_at=0, lease_until=0,
            ))
    listing = client.get("/api/analyses/history", headers=owner)
    assert listing.status_code == 200
    (run,) = listing.json()["runs"]
    assert run["version_id"] == uploaded["version_id"]
    assert client.get("/api/analyses/history", headers=other).json()["runs"] == []
    assert client.get("/api/analyses/history").status_code in {401, 403}
    url = f"/api/analyses/{run['analysis_id']}/report"
    assert client.get(url, headers=other).status_code == 404
    assert client.get(url + ".html", headers=other).status_code == 404
    assert client.get(url + ".pdf", headers=other).status_code == 404
    assert client.post(url + "/narrative", headers=other).status_code == 404
    assert client.post(url + "/narrative", headers=owner).status_code == 503
    body = client.get(url, headers=owner)
    assert body.status_code == 200
    assert body.json()["run_id"] == run["run_id"]
    assert body.json()["zip_artifact_id"] is None
    assert [attempt["stage"] for attempt in body.json()["attempts"]] == ["REJECTED", "APPLICABLE"]
    assert all(
        row["status"] == "NOT_COMPARABLE" for row in body.json()["measurements"]
    )
    html = client.get(url + ".html", headers=owner)
    assert html.status_code == 200
    assert html.headers["Content-Security-Policy"] == "default-src 'none'; sandbox"
    assert html.headers["Cache-Control"].startswith("no-store")
    assert run["run_id"] in html.text
    pdf = client.get(url + ".pdf", headers=owner)
    assert pdf.status_code == 200
    assert pdf.headers["Content-Type"] == "application/pdf"
    assert pdf.headers["Content-Disposition"] == 'attachment; filename="genesis-report.pdf"'
    assert pdf.headers["Cache-Control"].startswith("no-store")
    assert pdf.headers["X-Content-Type-Options"] == "nosniff"
    assert pdf.content.startswith(b"%PDF-")
    assert run["run_id"].encode() in pdf.content
    assert "PRIVATE-REPORT-CONTENT" not in body.text + html.text
    assert b"PRIVATE-REPORT-CONTENT" not in pdf.content
    browser_session(client, owner)
    authenticated = client.get("/api/analyses/history", headers={"X-Genesis-Explorer": "1"})
    assert authenticated.status_code == 200
    assert authenticated.json()["runs"] == [run]
    assert client.get("/api/analyses/history").status_code == 403
    assert client.get(url, headers={"X-Genesis-Explorer": "1"}).status_code == 200


def _report_with_measurements():
    before, left = _reading("BASELINE", 50)
    after, right = _reading("CANDIDATE", 75)
    zero, proof = _reading("CANDIDATE", 0, unit="COUNT")
    rows = [
        comparison_row(before.name, before, after, {left.id: left, right.id: right}),
        comparison_row(zero.name, None, zero, {proof.id: proof}),
    ]
    return {
        "run_id": "run:verified", "version_id": "version:verified", "state": "FINALIZED",
        "measurements": rows, "attempts": [], "timeline": [],
        "new_quality_findings": [], "new_security_finding_ids": [],
        "private_source": "PRIVATE-REPORT-CONTENT", "provider_message": "PRIVATE-PROVIDER-TOKEN",
    }


def test_pdf_and_html_use_the_same_measurements_and_distinguish_missing_from_zero():
    data = _report_with_measurements()
    pdf = pdf_report(data)
    html = html_report(data)
    fields = {
        "Before": "50.0", "After": "75.0", "Change (%)": "50.0", "Percentage points": "25.0",
        "Before status": "MEASURED", "Before measurement ID": "metric:BASELINE",
        "After evidence": "evidence:CANDIDATE", "Comparison": "COMPARABLE",
        "Reason": "MEASUREMENT_MISSING",
    }
    for label, value in fields.items():
        escaped_label = label.replace("(", r"\(").replace(")", r"\)")
        assert f"{escaped_label}: {value}".encode() in pdf
        assert f"<td>{escape(value)}</td>" in html
    assert b"Before: N/A" in pdf and b"After: 0.0" in pdf
    assert "<td>COUNT</td><td>N/A</td><td>0.0</td>" in html
    for identity in ("run:verified", "version:verified", "FINALIZED"):
        assert identity.encode() in pdf and identity in html
    assert pdf == pdf_report(data)


@pytest.mark.asyncio
async def test_narrative_sends_only_bounded_choices_and_renders_own_evidence():
    data = _report_with_measurements()

    async def choose(options):
        assert options == (
            {"choice": 1, "measurement": "Business logic line coverage",
             "unit": "PERCENT", "comparable": True},
            {"choice": 2, "measurement": "Business logic line coverage",
             "unit": "COUNT", "comparable": False},
        )
        return [2, 1]

    second, first = await narrative(data, choose)
    assert second["text"] == (
        "Business logic line coverage (COUNT): before N/A, after 0.0. "
        "Comparison: NOT_COMPARABLE."
    )
    assert second["evidence_ids"] == ["evidence:CANDIDATE"]
    assert first["evidence_ids"] == ["evidence:BASELINE", "evidence:CANDIDATE"]
    assert "PRIVATE" not in str([first, second])


@pytest.mark.parametrize("result", [[3], [True], [1, 1], {"text": "955 evidence:invented"}])
@pytest.mark.asyncio
async def test_narrative_rejects_model_generated_claims_and_invalid_choices(result):
    async def choose(_):
        return result

    with pytest.raises(NarrativeUnavailable):
        await narrative(_report_with_measurements(), choose)


@pytest.mark.asyncio
async def test_slow_selector_never_publishes_partial_output(monkeypatch):
    async def choose(_):
        await asyncio.Event().wait()

    monkeypatch.setattr(narrative_service, "timeout", lambda _: asyncio.timeout(0))
    with pytest.raises(NarrativeUnavailable):
        await narrative(_report_with_measurements(), choose)


def test_unit_counts_require_selected_job_and_validated_archive():
    from backend.reporting.history import _unit_summary
    from backend.storage.source_snapshots import SnapshotCorrupt

    job = "job:" + "a" * 64
    receipt = {"selected": [{"job_id": job}], "verdict": "VALIDATED"}
    summary = {
        "denominator": 1, "solved": 1, "rejected": 0, "still_open": 0, "kept_at_v0": 0,
        "units": [{"job_id": job, "stage": "APPLICABLE", "selected": True,
                   "solved": True, "kept_at_v0": False}],
    }
    proof = {"unit_outcomes": summary}
    assert _unit_summary(proof, receipt, "artifact:archive") == proof
    assert _unit_summary({}, receipt, None) == {}
    with pytest.raises(SnapshotCorrupt):
        _unit_summary(proof, receipt, None)
    with pytest.raises(SnapshotCorrupt):
        _unit_summary(proof, {**receipt, "selected": []}, "artifact:archive")
    for key, value in (("denominator", 2), ("rejected", 1), ("solved", True)):
        with pytest.raises(SnapshotCorrupt):
            _unit_summary({"unit_outcomes": {**summary, key: value}}, receipt, "artifact:archive")
