"""Run Gate 1 patch jobs through the existing isolated candidate validator."""

import asyncio
from collections.abc import Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from backend.core.schemas.models import ContractBundle
from backend.core.schemas.validation import ContractViolation, PatchPolicy, canonical_sha256, check
from backend.refactoring.conflicts import Job, JobResult, Scheduler
from backend.refactoring.conflicts.dag import TaskDAG, build_approved_dag
from backend.refactoring.conflicts.scheduler import WorkerRejected
from backend.refactoring.context.budget import TokenMeasure
from backend.refactoring.context.gate1 import ApprovedSelection, load_approval, load_java_symbols
from backend.refactoring.patch_manager import Egress, PatchDraft, PatchManager
from backend.refactoring.patch_scope import Limits
from backend.refactoring.providers import Failure, GenerationFailed, ProviderRegistry
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.validation.candidates.pilot import JavaPilot
from backend.validation.candidates.profiles import profile_kwargs
from backend.validation.candidates.service import CandidateValidator
from backend.workers.patch_requests import PatchRequest

from .feedback import Feedback, TransportFailure, validation_feedback
from .ledger import LEASE_SECONDS, Reservation, RetryLedger, RetryResult, ValidationReceipt

_TRANSPORT = {Failure.RATE_LIMIT, Failure.TIMEOUT, Failure.PROVIDER_ERROR}
_MALFORMED = {Failure.INVALID_RESPONSE, Failure.INVALID_PATCH}


def _transport_failure(error: GenerationFailed) -> TransportFailure:
    status = error.http_status
    after = error.retry_after
    return TransportFailure(
        code=error.failure, status=status if type(status) is int and 100 <= status <= 599 else None,
        retry_after=after if type(after) is int and 0 <= after <= 9_999_999 else None,
    )


def _pilot_fingerprint(pilot: JavaPilot | None):
    if pilot is None:
        return None
    if not isinstance(pilot, JavaPilot):
        return {
            "component": pilot.component.as_dict(),
            "suite": pilot.frozen.suite.model_dump(mode="json"),
            "manifest": sha256(pilot.frozen.manifest).hexdigest(),
        }
    return {
        "paths": [pilot.source, pilot.pom, pilot.fixed_test],
        "suite": pilot.frozen.suite.model_dump(mode="json"),
        "manifest": sha256(pilot.frozen.manifest).hexdigest(),
        "characterization": None if pilot.characterization is None else
        sha256(pilot.characterization).hexdigest(),
    }


@asynccontextmanager
async def _keep_claim(ledger: RetryLedger, plan: TaskDAG, slot: Reservation):
    async def renew():
        while True:
            await asyncio.sleep(LEASE_SECONDS / 3)
            if not ledger.renew(plan, slot):
                return

    heartbeat = asyncio.create_task(renew())
    try:
        yield
    finally:
        heartbeat.cancel()
        try:
            await asyncio.gather(heartbeat, return_exceptions=True)
        finally:
            ledger.release(slot)


class RetryRequests:
    """Worker entry point for approved, version-bound generation and validation."""

    def __init__(self, validator: CandidateValidator, registry: ProviderRegistry, egress: Egress):
        self._validator = validator
        self._snapshots = validator.sandbox.snapshots
        self._egress = egress
        self._provider = registry.get(egress.provider)
        self._scheduler = Scheduler(self._snapshots, max_parallel=self._provider.max_parallel)
        self._ledger = RetryLedger(self._snapshots.engine)

    async def run(
        self, request: PatchRequest, *, measure_context: TokenMeasure,
        effects: Mapping[str, str], quality_paths: tuple[str, ...], pilot: JavaPilot | None = None,
        reviewed_java: ContractBundle | None = None,
        reviewed_masks: Mapping[str, frozenset[int]] | None = None,
        protected_paths: tuple[str, ...] = (), limits: Limits = Limits(),
        unit_scoped: bool = False,
    ) -> dict[str, JobResult[RetryResult]]:
        if request.egress != self._egress:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        approval = load_approval(
            self._snapshots, actor_id=request.actor_id, analysis_id=request.analysis_id,
            selection_id=request.selection_id,
        )
        scope = approval.bundle.scope
        metadata = self._snapshots.describe(request.actor_id, scope.version_id)
        consent = any(
            item["kind"] == "cloud_transmission" and item["granted"] is True
            and item["actor_id"] == request.actor_id for item in metadata["consents"]
        )
        if not consent:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        if pilot is not None:
            check(
                pilot.frozen.suite in approval.bundle.test_suites
                and sha256(pilot.frozen.manifest).hexdigest() == pilot.frozen.suite.sha256,
                "VALIDATION_FAILED", "test_suites",
            )
        java = reviewed_java
        if java is None:
            java = load_java_symbols(self._snapshots, approval)
        plan = build_approved_dag(
            approval, java, max_tokens=self._egress.max_prompt_tokens,
            measure_tokens=measure_context, effect_evidence_ids=effects,
            unit_scoped=unit_scoped,
        )
        if unit_scoped:
            self._ledger.bind_units(plan)
        masks = dict(reviewed_masks or {})
        manager = PatchManager(
            approval, self._provider, self._egress, cloud_consent=consent, limits=limits,
            protected_paths=protected_paths, reviewed_masks=masks,
        )
        quality_paths = tuple(sorted(set(quality_paths)))
        policy_digest = canonical_sha256({
            "egress": asdict(self._egress), "provider_model": self._provider.model,
            "limits": asdict(limits), "protected": sorted(set(protected_paths)),
            "masks": {path: sorted(lines) for path, lines in masks.items()},
            "quality_scope": list(quality_paths),
            "suite": [suite.model_dump(mode="json") for suite in approval.bundle.test_suites],
            "pilot": _pilot_fingerprint(pilot),
            "sandbox_policy": self._validator.sandbox.consent_version,
            "sandbox_image": getattr(self._validator.sandbox.runtime, "image_id", None),
        })

        async def submit(job: Job, workspace: Path) -> RetryResult:
            fingerprint = canonical_sha256(["F11-RETRY:1", job.input_sha256, policy_digest])
            policy = PatchPolicy(
                scope, job.write_paths, tuple(approval.bundle.files),
                tuple(approval.bundle.test_suites),
            )
            policy = replace(policy, protected_paths=policy.protected_paths + protected_paths)
            result = await self._run_job(
                plan, job, fingerprint, approval, manager, policy, quality_paths, pilot, limits,
                workspace,
            )
            if result.for_final_approval() is None:
                raise WorkerRejected(result)
            return result

        return await self._scheduler.run(plan, submit)

    async def _run_job(
        self, plan, job, fingerprint, approval, manager, policy, quality_paths, pilot, limits,
        first_workspace,
    ) -> RetryResult:
        generation_workspace = first_workspace
        while slot := self._ledger.claim(plan, job, fingerprint):
            async with _keep_claim(self._ledger, plan, slot):
                draft = slot.draft
                if draft is None:
                    try:
                        draft = await self._generate(plan, job, manager, slot, generation_workspace)
                    except GenerationFailed as error:
                        if error.failure in _TRANSPORT:
                            transport = _transport_failure(error)
                            retryable = (transport.status is None or transport.status == 429
                                         or transport.status >= 500)
                            if self._ledger.record_transport(
                                plan, slot, transport, retryable=retryable,
                            ):
                                generation_workspace = None
                                continue
                            break
                        if error.failure in _MALFORMED:
                            self._ledger.complete(
                                plan, slot, "REJECTED", Feedback(reasons=(error.failure.value,)),
                            )
                            generation_workspace = None
                            continue
                        self._ledger.complete(
                            plan, slot, "UNVERIFIED",
                            Feedback(reasons=("GENERATION_PRECONDITION_FAILED",)),
                        )
                        break
                    except ContractViolation:
                        self._ledger.complete(
                            plan, slot, "REJECTED", Feedback(reasons=("INVALID_PATCH",)),
                        )
                        generation_workspace = None
                        continue
                    except (OSError, SnapshotCorrupt, SnapshotUnavailable):
                        self._ledger.complete(
                            plan, slot, "UNVERIFIED",
                            Feedback(reasons=("V0_OR_WORKSPACE_INTEGRITY",)),
                        )
                        break
                    if not self._ledger.stage(plan, slot, draft):
                        break
                await self._validate(
                    plan, slot, approval, draft, policy, quality_paths, pilot, limits,
                )
                generation_workspace = None
        return self._ledger.result(plan, job, fingerprint)

    async def _generate(
        self, plan: TaskDAG, job: Job, manager: PatchManager, slot: Reservation,
        workspace: Path | None,
    ) -> PatchDraft:
        async def generate(root: Path):
            sources = {path: (root / path).read_bytes()
                       for path in set(job.read_paths) | set(job.write_paths)}
            return await manager.generate(
                job, sources, attempt=slot.attempt,
                mark_dispatch=lambda: self._ledger.dispatch(plan, slot),
            )

        if workspace is not None and slot.attempt.number == 1:
            return await generate(workspace)
        with self._snapshots.workspace(plan.actor_id, plan.version_id, "candidate") as copy:
            if copy.baseline_sha256 != plan.baseline_sha256:
                raise SnapshotCorrupt("The attempt workspace does not match Gate 1.")
            return await generate(copy.path)

    async def _validate(
        self, plan: TaskDAG, slot: Reservation, approval: ApprovedSelection, draft: PatchDraft,
        policy: PatchPolicy, quality_paths: tuple[str, ...], pilot: JavaPilot | None,
        limits: Limits,
    ) -> None:
        # Keep the scheduler slot and the lease while an isolated subprocess is cleaning up.
        pending = asyncio.create_task(asyncio.to_thread(
            self._validator.validate, actor_id=plan.actor_id, baseline=approval.bundle, draft=draft,
            policy=policy, quality_paths=quality_paths, limits=limits, **profile_kwargs(pilot),
        ))
        try:
            outcome = await asyncio.shield(pending)
        except asyncio.CancelledError:
            await asyncio.gather(pending, return_exceptions=True)
            raise

        status = outcome.applicability
        check(status in {"APPLICABLE", "REJECTED", "UNVERIFIED"}, "VALIDATION_FAILED", "attempt_id")
        if outcome.validation is not None:
            check(
                outcome.validation.scope == draft.candidate.scope
                and outcome.validation.candidate_ids == [draft.candidate.id],
                "VALIDATION_FAILED", "attempt_id",
            )
        if status == "REJECTED" and any(reason in (
            "V0_OR_WORKSPACE_INTEGRITY", "FROZEN_SUITE_OUTSIDE_POLICY",
        ) for reason in outcome.reasons):
            status = "UNVERIFIED"
        receipt = None
        if outcome.bundle is not None:
            receipt = ValidationReceipt(bundle=outcome.bundle, payloads=outcome.artifact_payloads)
        if status == "APPLICABLE":
            check(
                receipt is not None and outcome.candidate is not None
                and outcome.validation is not None
                and outcome.candidate.id == draft.candidate.id
                and outcome.candidate.applicability == "APPLICABLE",
                "VALIDATION_FAILED", "attempt_id",
            )
        self._ledger.complete(
            plan, slot, status, None if status == "APPLICABLE" else validation_feedback(outcome),
            receipt,
        )
