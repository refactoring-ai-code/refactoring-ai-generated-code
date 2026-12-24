"""Authenticated HTTP surface for Project Genesis source intake."""

from __future__ import annotations

import json
import os
import re
from base64 import b64encode
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from importlib.util import find_spec
from ipaddress import ip_address
from threading import BoundedSemaphore
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy.exc import SQLAlchemyError

from backend.analyzers.security.pipeline import scan_version
from backend.analyzers.security.sessions import (
    GRANT_SECONDS,
    SESSION_SECONDS,
    BrowserSessions,
    SessionLimit,
)
from backend.analyzers.security.snapshot import InvalidSnapshot
from backend.app.config import Settings
from backend.core.schemas.validation import ContractViolation
from backend.core.workflow import Mutation, WorkflowError
from backend.core.workflow_http import post_mutation, workflow_error_response
from backend.refactoring.security_context import security_prompt
from backend.reporting.security_scan import security_pdf
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import (
    MAX_BODY_BYTES,
    MAX_ENTRIES,
    InputRejected,
    Intake,
    decode_bytes,
    zip_intake,
)
from backend.storage.source_snapshots import (
    CONSENT_KINDS,
    Policy,
    SnapshotCorrupt,
    SnapshotUnavailable,
    SourceSnapshots,
)

router = APIRouter(prefix="/api", tags=["source intake"])
_TOKEN = re.compile(r"[0-9a-f]{64}")
_LABEL = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_NO_CACHE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
_BROWSER_COOKIE = "genesis_scan_session"
_TEMP_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_VERSION = re.compile(r"version:[0-9a-f]{32}")
_SCAN_SLOTS = BoundedSemaphore(2)


class StrictBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Decision(StrictBody):
    version: str
    granted: bool


class ConsentDecisions(StrictBody):
    terms: Decision
    retention: Decision
    cloud_transmission: Decision
    dynamic_execution: Decision


class UploadBase(StrictBody):
    consents: ConsentDecisions
    selected_language: (
        Literal["java", "python", "javascript", "typescript", "csharp", "go", "cpp"] | None
    ) = None


class UploadZip(UploadBase):
    kind: Literal["zip"]
    data_base64: str


class FolderFile(StrictBody):
    path: str
    data_base64: str


class UploadFolder(UploadBase):
    kind: Literal["folder"]
    files: list[FolderFile] = Field(min_length=1, max_length=MAX_ENTRIES)


class UploadSnippet(UploadBase):
    kind: Literal["snippet"]
    filename: str
    text: str


_UPLOAD = TypeAdapter(
    Annotated[UploadZip | UploadFolder | UploadSnippet, Field(discriminator="kind")]
)


@dataclass(frozen=True)
class InputService:
    snapshots: SourceSnapshots
    policy: Policy
    actor_digests: dict[str, str]
    browser_sessions: BrowserSessions


def _reject_duplicate_keys(pairs: list[tuple]) -> dict:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON field.")
    return value


def _configured_input() -> tuple[Policy, dict[str, str]] | None:
    actors = os.getenv("GENESIS_INPUT_ACTOR_DIGESTS")
    raw_policy = os.getenv("GENESIS_INPUT_POLICY")
    if actors is None or raw_policy is None:
        return None
    try:
        digests = json.loads(actors, object_pairs_hook=_reject_duplicate_keys)
        payload = json.loads(raw_policy, object_pairs_hook=_reject_duplicate_keys)
        versions = payload["versions"]
        days = payload["retention_days"]
        if (
            not isinstance(digests, dict)
            or not 1 <= len(digests) <= 1000
            or len(set(digests.values())) != len(digests)
            or not isinstance(versions, dict)
            or set(versions) != set(CONSENT_KINDS)
            or any(not _LABEL.fullmatch(version) for version in versions.values())
            or type(days) is not int
            or not 1 <= days <= 3650
        ):
            return None
        for actor, digest in digests.items():
            Mutation(actor, "startup-validation")
            if not _TOKEN.fullmatch(digest):
                return None
    except (KeyError, TypeError, ValueError, RecursionError):
        return None
    return Policy(versions, days), digests


@asynccontextmanager
async def input_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Enable source intake only when authentication and policy are configured."""
    app.state.input_service = None
    config = _configured_input()
    if config is None:
        yield
        return
    policy, digests = config
    path = Settings.from_environment().database_path
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        # Health may already have created the file. Limit access before source writes.
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            path.chmod(0o600)
        else:
            os.close(descriptor)
    engine = state_engine(path)
    try:
        await run_in_threadpool(migrate_state, engine)

        if find_spec("backend.validation") is not None:
            from backend.validation.finalize.store import initialize_finalizations

            await run_in_threadpool(initialize_finalizations, engine)
        app.state.input_service = InputService(
            SourceSnapshots(engine), policy, digests, BrowserSessions(),
        )
        yield
    finally:
        app.state.patch_worker = None
        app.state.input_service = None
        engine.dispose()


def _service(request: Request) -> InputService:
    service = getattr(request.app.state, "input_service", None)
    if service is None:
        raise HTTPException(503, "Source intake is unavailable.", headers=_NO_CACHE)
    return service


def _identity(request: Request) -> tuple[InputService, str]:
    service = _service(request)
    values = request.headers.getlist("Authorization")
    if len(values) == 1:
        scheme, _, token = values[0].partition(" ")
        if scheme.lower() == "bearer" and _TOKEN.fullmatch(token):
            supplied = sha256(token.encode("ascii")).hexdigest()
            for actor, digest in service.actor_digests.items():
                if compare_digest(supplied, digest):
                    return service, actor
    raise HTTPException(
        401,
        "Authentication required.",
        headers={**_NO_CACHE, "WWW-Authenticate": "Bearer"},
    )


def _snapshot_error(error: Exception) -> HTTPException:
    if isinstance(error, SnapshotUnavailable):
        return HTTPException(404, "Source snapshot is unavailable.", headers=_NO_CACHE)
    return HTTPException(503, "Source snapshot is unavailable.", headers=_NO_CACHE)


async def _request_body(request: Request, *, limit: int | None = None) -> bytearray:
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(415, "A JSON request is required.", headers=_NO_CACHE)
    if request.headers.get("content-encoding", "identity").lower() != "identity":
        raise HTTPException(415, "Unsupported request encoding.", headers=_NO_CACHE)
    limit = MAX_BODY_BYTES if limit is None else limit
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "Upload exceeds the request size limit.", headers=_NO_CACHE)
        body.extend(chunk)
    return body


def _upload(raw: bytearray, policy: Policy) -> tuple[UploadBase, Intake, dict[str, bool]]:
    try:
        request = _UPLOAD.validate_python(
            json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
        )
    except (ValueError, RecursionError):
        raise InputRejected("Invalid source intake request.") from None
    submissions = request.consents
    if any(getattr(submissions, key).version != policy.versions[key] for key in CONSENT_KINDS):
        raise InputRejected("Consent policy version no longer applies.")
    decisions = {key: getattr(submissions, key).granted for key in CONSENT_KINDS}
    if not decisions["terms"] or not decisions["retention"]:
        raise InputRejected("Explicit terms and retention consent are required.")
    if isinstance(request, UploadZip):
        return request, zip_intake(decode_bytes(request.data_base64)), decisions
    result = Intake()
    if isinstance(request, UploadFolder):
        for item in request.files:
            path = result.register(item.path)
            result.add_bytes(path, decode_bytes(item.data_base64))
    else:
        path = result.register(request.filename)
        try:
            data = request.text.encode("utf-8")
        except UnicodeError:
            raise InputRejected("Invalid snippet encoding.") from None
        result.add_bytes(path, data)
    return request, result.finish(), decisions


def _store_upload(raw: bytearray, service: InputService, mutation: Mutation) -> dict:
    upload, intake, decisions = _upload(raw, service.policy)
    return service.snapshots.create(
        intake, upload.kind, upload.selected_language, decisions, service.policy, mutation
    )


@router.get("/input-policy")
def input_policy(request: Request) -> JSONResponse:
    service, _ = _identity(request)
    return JSONResponse(
        {
            "versions": dict(service.policy.versions),
            "retention_days": service.policy.retention_days,
        },
        headers=_NO_CACHE,
    )


@router.post("/projects", status_code=201)
async def create_project(request: Request) -> JSONResponse:
    service, actor = _identity(request)
    try:
        mutation = post_mutation(request, actor)
        raw = await _request_body(request)
        result = await run_in_threadpool(_store_upload, raw, service, mutation)
    except WorkflowError as error:
        response = workflow_error_response(error, f"request:{os.urandom(16).hex()}")
        response.headers.update(_NO_CACHE)
        return response
    except InputRejected as error:
        raise HTTPException(422, str(error), headers=_NO_CACHE) from None
    except (SQLAlchemyError, SnapshotCorrupt, SnapshotUnavailable) as error:
        raise _snapshot_error(error) from None
    return JSONResponse(
        result,
        status_code=201,
        headers={**_NO_CACHE, "Location": f"/api/versions/{result['version_id']}/source"},
    )


@router.get("/versions/{version_id}/source")
def source_manifest(request: Request, version_id: str) -> JSONResponse:
    service, actor = _identity(request)
    try:
        return JSONResponse(service.snapshots.describe(actor, version_id), headers=_NO_CACHE)
    except (SQLAlchemyError, SnapshotCorrupt, SnapshotUnavailable) as error:
        raise _snapshot_error(error) from None


@router.get("/versions/{version_id}/source/download")
def source_download(request: Request, version_id: str) -> Response:
    service, actor = _identity(request)
    try:
        checksum, data = service.snapshots.download(actor, version_id)
    except (SQLAlchemyError, SnapshotCorrupt, SnapshotUnavailable) as error:
        raise _snapshot_error(error) from None
    return Response(
        data,
        media_type="application/zip",
        headers={
            **_NO_CACHE,
            "Content-Disposition": 'attachment; filename="source-v0.zip"',
            "X-Genesis-Manifest-Sha256": checksum,
        },
    )


def _secure_transport(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    if request.url.scheme == "http" and request.url.hostname in {"localhost", "127.0.0.1", "::1"}:
        peer = request.client
        try:
            if peer and ip_address(peer.host).is_loopback:
                return False
        except ValueError:
            pass
    raise HTTPException(403, "Use HTTPS for browser access.", headers=_NO_CACHE)


def _same_origin(request: Request) -> None:
    origin = f"{request.url.scheme}://{request.url.netloc}"
    if request.headers.getlist("Origin") != [origin]:
        raise HTTPException(403, "Browser origin did not verify.", headers=_NO_CACHE)


@router.post("/security/session-grants")
def issue_security_grant(request: Request) -> JSONResponse:
    _secure_transport(request)
    service, actor = _identity(request)
    try:
        grant = service.browser_sessions.grant(actor)
    except SessionLimit:
        raise HTTPException(429, "Browser grant capacity reached.", headers=_NO_CACHE) from None
    return JSONResponse({"grant": grant, "expires_in": GRANT_SECONDS}, headers=_NO_CACHE)


@router.post("/security/session")
async def exchange_security_grant(request: Request) -> Response:
    secure = _secure_transport(request)
    _same_origin(request)
    service = _service(request)
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(415, "A JSON request is required.", headers=_NO_CACHE)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 256:
            raise HTTPException(413, "Browser grant request is too large.", headers=_NO_CACHE)
        raw.extend(chunk)
    try:
        data = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
        if (
            not isinstance(data, dict)
            or set(data) != {"grant"}
            or not isinstance(data["grant"], str)
            or not _TEMP_TOKEN.fullmatch(data["grant"])
        ):
            raise ValueError
        session = service.browser_sessions.exchange(data["grant"])
    except (ValueError, RecursionError):
        session = None
    except SessionLimit:
        raise HTTPException(429, "Browser session capacity reached.", headers=_NO_CACHE) from None
    if session is None:
        raise HTTPException(401, "Browser grant is invalid or expired.", headers=_NO_CACHE)
    response = Response(status_code=204, headers=_NO_CACHE)
    for path in ("/api/versions/", "/api/analyses/"):
        response.set_cookie(
            _BROWSER_COOKIE, session, max_age=SESSION_SECONDS, httponly=True, secure=secure,
            samesite="strict", path=path,
        )
    return response


def _scan_identity(
    request: Request, *, browser_read: bool = False,
) -> tuple[InputService, str]:
    _secure_transport(request)
    if request.headers.getlist("Authorization"):
        return _identity(request)
    service = _service(request)
    if browser_read:
        # This header requires a CORS preflight from a cross-origin page.
        if request.headers.getlist("X-Genesis-Explorer") != ["1"]:
            raise HTTPException(403, "Browser origin did not verify.", headers=_NO_CACHE)
        if request.headers.getlist("Origin"):
            _same_origin(request)
    else:
        _same_origin(request)
    token = request.cookies.get(_BROWSER_COOKIE)
    actor = (
        service.browser_sessions.actor(token) if token and _TEMP_TOKEN.fullmatch(token) else None
    )
    if actor is None:
        raise HTTPException(401, "A security scan session is required.", headers=_NO_CACHE)
    return service, actor


@router.post("/versions/{version_id}/security-scan")
def run_security_scan(request: Request, version_id: str) -> JSONResponse:
    service, actor = _scan_identity(request)
    if not _VERSION.fullmatch(version_id):
        raise HTTPException(404, "Source snapshot is unavailable.", headers=_NO_CACHE)
    if not _SCAN_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Scanner capacity reached.", headers=_NO_CACHE)
    try:
        scan = scan_version(service.snapshots, actor, version_id)
        body = {
            **scan.public,
            "prompt": security_prompt(scan),
            "report_pdf": b64encode(security_pdf(scan)).decode("ascii"),
        }
    except (SQLAlchemyError, SnapshotUnavailable, SnapshotCorrupt) as error:
        raise _snapshot_error(error) from None
    except (InvalidSnapshot, ContractViolation, OSError):
        raise HTTPException(
            503, "Security scan could not be verified.", headers=_NO_CACHE,
        ) from None
    finally:
        _SCAN_SLOTS.release()
    return JSONResponse(body, headers=_NO_CACHE)
