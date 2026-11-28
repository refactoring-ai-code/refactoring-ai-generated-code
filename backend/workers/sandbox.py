"""Separate operator worker for a single trusted sandbox request."""

from __future__ import annotations

import json
import os
import sys
from typing import Annotated

from backend.app.config import Settings
from backend.core.schemas.models import Identifier, Scope, TestSuite
from backend.storage.database import state_engine
from backend.storage.source_snapshots import SourceSnapshots
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, Operation, SandboxWorker
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

_MAX_REQUEST_BYTES = 256 * 1024


class FrozenInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    suite: TestSuite
    manifest: Annotated[str, Field(max_length=128 * 1024)]


class WorkerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    actor_id: Identifier
    scope: Scope
    operation: Operation
    argv: Annotated[list[str], Field(min_length=1, max_length=64)]
    frozen: FrozenInput | None = None


def main() -> int:
    # Input is supplied by a trusted dispatcher, never by the API or the state queue.
    raw = sys.stdin.buffer.read(_MAX_REQUEST_BYTES + 1)
    if len(raw) > _MAX_REQUEST_BYTES:
        print("Invalid sandbox worker request.", file=sys.stderr)
        return 2
    try:
        request = WorkerRequest.model_validate_json(raw)
        if not request.actor_id.startswith("actor:"):
            raise ValueError
        frozen = (
            FrozenTests(request.frozen.suite, request.frozen.manifest.encode("utf-8"))
            if request.frozen else None
        )
    except (ValidationError, ValueError):
        print("Invalid sandbox worker request.", file=sys.stderr)
        return 2

    try:
        engine = state_engine(Settings.from_environment().database_path)
        try:
            worker = SandboxWorker(
                SourceSnapshots(engine),
                DockerSandbox(os.getenv("GENESIS_SANDBOX_IMAGE_ID")),
                os.getenv("GENESIS_SANDBOX_CONSENT_VERSION"),
            )
            outcome = worker.execute(
                actor_id=request.actor_id, scope=request.scope, operation=request.operation,
                argv=tuple(request.argv), frozen=frozen,
            )
        finally:
            engine.dispose()
    except (OSError, ValueError, SQLAlchemyError):
        print("Sandbox worker unavailable.", file=sys.stderr)
        return 2

    print(json.dumps({
        "receipt": json.loads(outcome.receipt),
        "evidence": outcome.evidence.model_dump(mode="json") if outcome.evidence else None,
    }, separators=(",", ":")))
    return 0 if outcome.result.status == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
