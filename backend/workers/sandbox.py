"""Separate operator worker for a single trusted sandbox request."""

from __future__ import annotations

import json
import os
import sys
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from backend.app.config import Settings
from backend.core.schemas.models import Identifier, Scope, TestSuite
from backend.storage.database import state_engine
from backend.storage.source_snapshots import SourceSnapshots
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, Operation, SandboxWorker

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
    argv: Annotated[list[str], Field(min_length=1, max_length=64)] | None = None
    frozen: FrozenInput | None = None
    java_pilot: bool = False
    characterization: Annotated[str, Field(min_length=1, max_length=16 * 1024)] | None = None
    baseline_scope: Scope | None = None


def main() -> int:
    # Input is supplied by a trusted dispatcher, never by the API or the state queue.
    raw = sys.stdin.buffer.read(_MAX_REQUEST_BYTES + 1)
    if len(raw) > _MAX_REQUEST_BYTES:
        print("Invalid sandbox worker request.", file=sys.stderr)
        return 2
    try:
        request = WorkerRequest.model_validate_json(raw)
        if (
            not request.actor_id.startswith("actor:")
            or request.java_pilot == (request.argv is not None)
            or not request.java_pilot and request.characterization is not None
            or request.baseline_scope is not None and (
                not request.java_pilot or request.operation != "test"
            )
        ):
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
                argv=tuple(request.argv or ()), frozen=frozen, java_pilot=request.java_pilot,
                characterization=(
                    request.characterization.encode("utf-8") if request.characterization else None
                ),
                baseline_scope=request.baseline_scope,
            )
        finally:
            engine.dispose()
    except (OSError, ValueError, SQLAlchemyError):
        print("Sandbox worker unavailable.", file=sys.stderr)
        return 2

    response = {
        "receipt": json.loads(outcome.receipt),
        "evidence": outcome.evidence.model_dump(mode="json") if outcome.evidence else None,
    }
    if outcome.java is not None:
        response["java"] = outcome.java.facts
        if outcome.java.frozen_manifest is not None:
            response["frozen_manifest"] = outcome.java.frozen_manifest.decode("utf-8")
        if outcome.java.comparison_baseline is not None:
            response["baseline_evidence"] = outcome.java.comparison_baseline.model_dump(mode="json")
    print(json.dumps(response, separators=(",", ":")))
    if outcome.java is not None and request.operation != "build":
        return 0 if outcome.java.facts["test"]["outcome"] == "PASSED" else 1
    return 0 if outcome.result.status == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
