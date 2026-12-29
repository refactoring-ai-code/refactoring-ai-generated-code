"""Read and approve mixed runs prepared by a trusted operator profile."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select

from backend.api.source_input import _NO_CACHE, _identity
from backend.core.workflow import Gate, WorkflowError
from backend.reporting.pdf import pdf_report
from backend.reporting.routes import html_report
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.storage.state_schema import runs
from backend.validation.finalize.mixed_delivery import deliveries

router = APIRouter(prefix="/api/mixed", tags=["mixed delivery"])


def _owner(request):
    service, actor = _identity(request)
    delivery = getattr(request.app.state, "mixed_delivery", None)
    if not delivery or delivery.store is not service.snapshots:
        raise HTTPException(404, "Mixed delivery unavailable")
    return delivery, actor


@router.get("/history")
def history(request: Request):
    delivery, actor = _owner(request)
    with delivery.store.engine.connect() as db:
        ids = db.scalars(
            select(runs.c.analysis_id)
            .join(deliveries)
            .where(runs.c.actor_id == actor, deliveries.c.archive.is_not(None))
            .order_by(runs.c.created_at.desc())
            .limit(50)
        ).all()
    try:
        data = [delivery.read(actor, item)[0] for item in ids]
    except (SnapshotCorrupt, SnapshotUnavailable):
        raise HTTPException(409, "History integrity check failed") from None
    return JSONResponse({"runs": data}, headers=_NO_CACHE)


@router.post("/{analysis}/{gate}")
def approve(
    request: Request,
    analysis: str,
    gate: Literal["select", "approve"],
    inventory: str,
    subject: str | None = None,
):
    delivery, actor = _owner(request)
    keys = request.headers.getlist("Idempotency-Key")
    if len(keys) != 1 or not keys[0].isascii() or not 1 <= len(keys[0]) <= 128:
        raise HTTPException(400, "Invalid request identity")
    try:
        decision = Gate.ISSUE_SELECTION if gate == "select" else Gate.PATCH_APPROVAL
        value = delivery.approve(actor, analysis, decision, keys[0], inventory, subject)
        return JSONResponse(value, headers=_NO_CACHE)
    except SnapshotUnavailable:
        raise HTTPException(404, "Unknown analysis") from None
    except (WorkflowError, SnapshotCorrupt, ValueError):
        raise HTTPException(409, "Approval unavailable") from None


@router.get("/{analysis}/{kind}")
def read(request: Request, analysis: str, kind: Literal["menu", "report", "html", "pdf", "zip"]):
    delivery, actor = _owner(request)
    try:
        if kind == "menu":
            return JSONResponse(delivery.menu(actor, analysis), headers=_NO_CACHE)
        data, archive = delivery.read(actor, analysis)
    except SnapshotUnavailable:
        raise HTTPException(404, "Unavailable") from None
    except SnapshotCorrupt:
        raise HTTPException(409, "Verification required") from None
    if kind == "report":
        return JSONResponse(data, headers=_NO_CACHE)
    if kind == "html":
        return Response(html_report(data), media_type="text/html", headers=_NO_CACHE)
    if kind == "pdf":
        return Response(pdf_report(data), media_type="application/pdf", headers=_NO_CACHE)
    return Response(
        archive,
        media_type="application/zip",
        headers={**_NO_CACHE, "Content-Disposition": 'attachment; filename="combined.zip"'},
    )
