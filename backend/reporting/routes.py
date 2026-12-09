"""Read-only access to the owner's evidence history and report downloads."""

from html import escape
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, Response

from backend.api.analysis_routes import _ERRORS, _error
from backend.api.source_input import _NO_CACHE, _scan_identity
from backend.reporting.history import history, report
from backend.reporting.narrative import NarrativeUnavailable, narrative
from backend.reporting.pdf import pdf_report
from backend.reporting.presentation import report_identity, report_tables, report_text

router = APIRouter(prefix="/api", tags=["reporting"])


def html_report(data: dict) -> str:
    sections = []
    for table in report_tables(data):
        columns = "".join(f"<th scope='col'>{escape(label)}</th>" for label in table.columns)
        rows = "".join(
            "<tr>" + "".join(f"<td>{escape(report_text(value))}</td>" for value in row) + "</tr>"
            for row in table.rows
        )
        sections.append(
            f"<h2>{escape(table.title)}</h2><table><thead><tr>{columns}</tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    identity = " · ".join(f"{label} {escape(value)}" for label, value in report_identity(data))
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<title>Genesis evidence report</title><body><h1>Genesis evidence report</h1>"
        f"<p>{identity}</p>" + "".join(sections) + "</body></html>"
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
            })
        selector = getattr(request.app.state, "report_selector", None)
        return JSONResponse({**data, "narrative_available": callable(selector)}, headers=_NO_CACHE)
    except _ERRORS as error:
        return _error(error, f"request:{uuid4().hex}")


@router.get("/analyses/{analysis_id}/report.pdf")
def download_pdf(request: Request, analysis_id: str):
    try:
        service, actor = _scan_identity(request, browser_read=True)
        data = report(service.snapshots.engine, actor, analysis_id)
        try:
            content = pdf_report(data)
        except Exception:
            raise HTTPException(503, "PDF could not be generated. Try again.") from None
        return Response(content, media_type="application/pdf", headers={
            **_NO_CACHE, "Content-Disposition": 'attachment; filename="genesis-report.pdf"',
        })
    except _ERRORS as error:
        return _error(error, f"request:{uuid4().hex}")


@router.post("/analyses/{analysis_id}/report/narrative")
async def report_narrative(request: Request, analysis_id: str):
    try:
        service, actor = _scan_identity(request)
        data = await run_in_threadpool(report, service.snapshots.engine, actor, analysis_id)
        choose = getattr(request.app.state, "report_selector", None)
        if not callable(choose):
            raise HTTPException(503, "Report narration is unavailable.")
        try:
            statements = await narrative(data, choose)
        except NarrativeUnavailable:
            raise HTTPException(503, "Report narration is unavailable.") from None
        return JSONResponse({"statements": statements}, headers=_NO_CACHE)
    except _ERRORS as error:
        return _error(error, f"request:{uuid4().hex}")
