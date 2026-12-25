"""Dispatch the persisted Gate 1 selection using trusted worker inputs only."""

import asyncio
import logging
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, PositiveInt
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.schemas.models import ContractBundle
from backend.core.schemas.validation import ContractViolation
from backend.refactoring.context.gate1 import load_approval
from backend.refactoring.patch_manager import Egress
from backend.refactoring.providers import GenerationFailed, ProviderRegistry
from backend.refactoring.providers.groq import Groq
from backend.refactoring.providers.ollama_cloud import OllamaCloud
from backend.refactoring.retry.service import RetryRequests
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.storage.state_schema import analysis_results
from backend.validation.candidates.pilot import JavaPilot
from backend.validation.candidates.profiles import quality_paths, resolve_profile
from backend.validation.candidates.service import CandidateValidator
from backend.validation.finalize.validation import _quality_paths
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import SandboxWorker
from backend.workers.patch_requests import PatchRequest


class ReviewedInputs(BaseModel):
    """Operator-local evidence. Never take an evidence file or consent from HTTP."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    catalog: ContractBundle
    effects: dict[str, str]
    masks: dict[str, frozenset[PositiveInt]]


class PatchWorker:
    def __init__(self, service):
        self.snapshots = service.snapshots
        sandbox = SandboxWorker(
            self.snapshots, DockerSandbox(os.getenv("GENESIS_SANDBOX_IMAGE_ID")),
            service.policy.versions["dynamic_execution"],
        )
        model = os.getenv("GENESIS_OLLAMA_CLOUD_MODEL")
        if model is None:
            provider = Groq(free_plan_confirmed=os.getenv("GENESIS_GROQ_FREE_PLAN") == "1")
        else:
            provider = OllamaCloud(
                model, zero_extra_cost=os.getenv("GENESIS_OLLAMA_ZERO_EXTRA_COST") == "1",
            )
        self.egress = Egress(provider.name)
        self.dispatcher = RetryRequests(
            CandidateValidator(sandbox), ProviderRegistry(provider), self.egress,
        )
        self._lock = asyncio.Lock()

    async def run(self, actor, analysis_id, selection_id):
        # A single provider slot is shared by concurrent submissions and HTTP replays.
        async with self._lock:
            approval = await asyncio.to_thread(
                load_approval, self.snapshots, actor_id=actor, analysis_id=analysis_id,
                selection_id=selection_id,
            )
            metadata = self.snapshots.describe(actor, approval.bundle.scope.version_id)
            if not any(c["kind"] == "cloud_transmission" and c["granted"] is True
                       and c["actor_id"] == actor for c in metadata["consents"]):
                return {}
            reviewed = None
            path = os.getenv("GENESIS_PATCH_REVIEW")
            if path:
                with Path(path).open("rb") as stream:
                    raw = stream.read(8_388_609)
                if len(raw) > 8_388_608:
                    raise ValueError("Review exceeds worker input limit.")
                reviewed = ReviewedInputs.model_validate_json(raw)
                if reviewed.catalog.scope != approval.bundle.scope:
                    raise ValueError("Review scope does not match the approved analysis.")
            with self.snapshots.engine.connect() as db:
                seal = db.scalar(select(analysis_results.c.frozen_manifest).where(
                    analysis_results.c.run_id == approval.bundle.scope.run_id,
                ))
            if not seal:
                raise SnapshotCorrupt("Missing approved seal.")
            pilot = resolve_profile(metadata, approval.sources, seal, approval.bundle.test_suites)
            paths = (_quality_paths(approval.bundle, approval.sources)
                     if isinstance(pilot, JavaPilot) else quality_paths(pilot))
            return await self.dispatcher.run(
                PatchRequest(actor, analysis_id, selection_id, self.egress),
                measure_context=len, unit_scoped=True, pilot=pilot,
                quality_paths=paths,
                reviewed_java=reviewed.catalog if reviewed else None,
                effects=reviewed.effects if reviewed else {},
                reviewed_masks=reviewed.masks if reviewed else {},
            )


async def after_selection(app, service, actor, analysis_id, selection_id):
    try:
        worker = getattr(app.state, "patch_worker", None)
        if worker is None or worker.snapshots is not service.snapshots:
            worker = app.state.patch_worker = PatchWorker(service)
        await worker.run(actor, analysis_id, selection_id)
    except (ContractViolation, GenerationFailed, SnapshotCorrupt, SnapshotUnavailable,
            SQLAlchemyError, OSError, ValueError):
        # Approval is committed. An identical replay resumes from the retry ledger.
        logging.warning("Patch dispatch unavailable. No unverified result was approved.")
