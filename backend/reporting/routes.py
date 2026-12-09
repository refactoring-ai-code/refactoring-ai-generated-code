"""Read-only access to the owner's evidence history and HTML report."""

from html import escape
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from backend.api.analysis_routes import _ERRORS, _error
from backend.api.source_input import _NO_CACHE, _scan_identity
from backend.reporting.history import history, report

router = APIRouter(prefix="/api", tags=["reporting"])


def _cell(value):
    return "<td>" + escape(str(value) if value is not None else "N/A") + "</td>"


def html_report(data: dict) -> str:
    metrics = []
    for row in data["measurements"]:
        values = [
            row["label"], row["unit"], row["before"]["value"], row["after"]["value"],
            row["percent_change"], row["percentage_points"], row["status"], row["reason"],
        ]
        for side in ("before", "after"):
            reading = row[side]
            ids = ", ".join(reading["evidence_ids"])
            values.extend((reading["measurement"], reading["id"], ids))
        metrics.append("<tr>" + "".join(map(_cell, values)) + "</tr>")
    attempts = "".join(
        "<tr>" + "".join(map(_cell, (
            item["attempt_id"], item["stage"], item["created_at"], item["transport_failure_count"],
        ))) + "</tr>" for item in data["attempts"]
    )
    new_findings = "".join(
        f"<li>{escape(item['tool'])}: {item['new_findings']} · {escape(item['evidence_id'])}</li>"
        for item in data["new_quality_findings"]
    )
    new_findings += "".join(
        "<li>" + escape(identifier) + "</li>" for identifier in data["new_security_finding_ids"]
    )
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<title>Genesis evidence report</title><body><h1>Genesis evidence report</h1>"
        f"<p>Run {escape(data['run_id'])} · Source {escape(data['version_id'])}"
        f" · {escape(data['state'])}</p>"
        "<h2>Before and after</h2><table><thead><tr><th>Measurement</th><th>Unit</th>"
        "<th>Before</th><th>After</th><th>Change (%)</th><th>Percentage points</th>"
        "<th>Comparison</th><th>Reason</th><th>Before status</th><th>Before measurement ID</th>"
        "<th>Before evidence</th><th>After status</th><th>After measurement ID</th>"
        "<th>After evidence</th></tr></thead><tbody>" + "".join(metrics) + "</tbody></table>"
        "<h2>Attempts</h2><table><thead><tr><th>Attempt</th><th>Stage</th><th>UTC time</th>"
        "<th>Transport failures</th></tr></thead><tbody>" + attempts + "</tbody></table>"
        "<h2>Recorded new findings</h2><ul>" + new_findings + "</ul></body></html>"
    )


@router.get("/analyses/history")
def list_history(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    try:
        service, actor = _scan_identity(request, browser_read=True)
        page = history(service.snapshots.engine, actor, limit, offset)
        return JSONResponse(page, headers=_NO_CACHE)
    except _ERRORS as error:
        return _error(error, f"request:{uuid4().hex}")


@router.get("/analyses/{analysis_id}/report")
@router.get("/analyses/{analysis_id}/report.html")
def analysis_report(request: Request, analysis_id: str):
    try:
        service, actor = _scan_identity(request, browser_read=True)
        data = report(service.snapshots.engine, actor, analysis_id)
        if request.url.path.endswith(".html"):
            return HTMLResponse(html_report(data), headers={
                **_NO_CACHE, "Content-Disposition": 'attachment; filename="genesis-report.html"',
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "X-Content-Type-Options": "nosniff",
            })
        return JSONResponse(data, headers=_NO_CACHE)
    except _ERRORS as error:
        return _error(error, f"request:{uuid4().hex}")
