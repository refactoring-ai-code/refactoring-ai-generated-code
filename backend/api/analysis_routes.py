"""CIR 1.0.0 HTTP entry points for the owner-bound Gate 1 workspace."""

import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from backend.api.issue_selection import IssueSelections
from backend.api.source_input import (
    _NO_CACHE,
    _reject_duplicate_keys,
    _request_body,
    _scan_identity,
)
from backend.core.schemas.models import (
    ContractBundle,
    ErrorEnvelope,
    IssueSelection,
    ResultEnvelope,
)
from backend.core.schemas.validation import ContractViolation
from backend.core.workflow import WorkflowError
from backend.core.workflow_http import post_mutation, workflow_error_response
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable

router = APIRouter(prefix="/api/analyses", tags=["issue selection"])


def _result(bundle: ContractBundle, request_id: str, headers: dict | None = None) -> JSONResponse:
    envelope = ResultEnvelope(
        schema_version="1.0.0",
        request_id=request_id,
        status="OK",
        data=bundle,
        next_cursor=None,
    )
    return JSONResponse(envelope.model_dump(mode="json"), headers={**_NO_CACHE, **(headers or {})})


def _error(error: Exception, request_id: str) -> JSONResponse:
    if isinstance(error, ContractViolation):
        status = {"STALE_SELECTION": 409, "FORBIDDEN_SCOPE": 403, "SCOPE_MISMATCH": 409}
        return JSONResponse(
            error.envelope(request_id),
            status_code=status.get(error.code, 422),
            headers=_NO_CACHE,
        )
    if isinstance(error, WorkflowError):
        response = workflow_error_response(error, request_id)
        response.headers.update(_NO_CACHE)
        return response
    if isinstance(error, HTTPException):
        status = error.status_code
        code = "UNAVAILABLE_CAPABILITY" if status == 503 else "FORBIDDEN_SCOPE"
        if status in (400, 413, 415, 422):
            code = "INVALID_CONTRACT"
    elif isinstance(error, SnapshotUnavailable):
        status, code = 404, "FORBIDDEN_SCOPE"
    elif isinstance(error, ValidationError):
        status, code = 422, "INVALID_CONTRACT"
    else:
        status, code = 503, "UNAVAILABLE_CAPABILITY"
    envelope = ErrorEnvelope(
        schema_version="1.0.0",
        request_id=request_id,
        status="ERROR",
        code=code,
        component="API",
        message="The analysis request could not be completed.",
        retryable=status == 503,
        details=[],
    )
    headers = (error.headers or {}) if isinstance(error, HTTPException) else {}
    return JSONResponse(
        envelope.model_dump(mode="json"),
        status_code=status,
        headers={**_NO_CACHE, **headers},
    )


_ERRORS = (
    ContractViolation,
    WorkflowError,
    HTTPException,
    SnapshotUnavailable,
    SnapshotCorrupt,
    ValidationError,
    SQLAlchemyError,
)


@router.get("/{analysis_id}/findings", response_model=ResultEnvelope)
def findings(request: Request, analysis_id: str) -> JSONResponse:
    request_id = f"request:{uuid4().hex}"
    try:
        service, actor = _scan_identity(request, browser_read=True)
        bundle, passing = IssueSelections(service.snapshots).findings(actor, analysis_id)
        return _result(
            bundle,
            request_id,
            {
                "X-Genesis-Actor": actor,
                "X-Genesis-Baseline": "PASS" if passing else "BLOCKED",
            },
        )
    except _ERRORS as error:
        return _error(error, request_id)


@router.get("/{analysis_id}/files/{file_id}")
def source(request: Request, analysis_id: str, file_id: str) -> Response:
    request_id = f"request:{uuid4().hex}"
    try:
        service, actor = _scan_identity(request, browser_read=True)
        content = IssueSelections(service.snapshots).source(actor, analysis_id, file_id)
        return Response(content, media_type="application/octet-stream", headers=_NO_CACHE)
    except _ERRORS as error:
        return _error(error, request_id)


@router.post("/{analysis_id}/issue-selections", response_model=ResultEnvelope)
async def select_issues(request: Request, analysis_id: str) -> JSONResponse:
    request_id = f"request:{uuid4().hex}"
    try:
        service, actor = _scan_identity(request)
        mutation = post_mutation(request, actor)
        raw = await _request_body(request, limit=256 * 1024)
        try:
            payload = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
        except (ValueError, RecursionError):
            raise ContractViolation("INVALID_CONTRACT") from None
        proposal = IssueSelection.model_validate(payload)
        result = await run_in_threadpool(
            IssueSelections(service.snapshots).select,
            analysis_id,
            proposal,
            mutation,
        )
        return _result(result, request_id)
    except _ERRORS as error:
        return _error(error, request_id)
