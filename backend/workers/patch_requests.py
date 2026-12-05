"""Gate 1 entry point for isolated cloud patch requests."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from backend.core.schemas.models import ContractBundle
from backend.core.schemas.validation import ContractViolation
from backend.refactoring.conflicts import Job, JobResult, Scheduler, build_approved_dag
from backend.refactoring.conflicts.scheduler import WorkerRejected
from backend.refactoring.context.budget import TokenMeasure
from backend.refactoring.context.gate1 import load_approval, load_java_symbols
from backend.refactoring.patch_manager import Egress, PatchManager, PatchOutcome
from backend.refactoring.patch_scope import Limits, source_allowed
from backend.refactoring.providers import Failure, GenerationFailed, ProviderRegistry
from backend.storage.source_snapshots import SourceSnapshots


@dataclass(frozen=True, slots=True, repr=False)
class PatchRequest:
    actor_id: str
    analysis_id: str
    selection_id: str
    egress: Egress


class PatchRequests:
    """Reuse a dispatcher and its provider-limited slots across submitted runs."""

    def __init__(self, snapshots: SourceSnapshots, registry: ProviderRegistry, egress: Egress):
        self._snapshots = snapshots
        self._provider = registry.get(egress.provider)
        self._egress = egress
        self._scheduler = Scheduler(snapshots, max_parallel=self._provider.max_parallel)

    async def run(
        self,
        request: PatchRequest,
        *,
        measure_context: TokenMeasure,
        effects: Mapping[str, str],
        reviewed_java: ContractBundle | None = None,
        reviewed_masks: Mapping[str, frozenset[int]] | None = None,
        protected_paths: tuple[str, ...] = (),
        limits: Limits = Limits(),
    ) -> dict[str, JobResult[PatchOutcome]]:
        if request.egress != self._egress:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        approval = load_approval(
            self._snapshots, actor_id=request.actor_id, analysis_id=request.analysis_id,
            selection_id=request.selection_id,
        )
        scope = approval.bundle.scope
        info = self._snapshots.describe(request.actor_id, scope.version_id)
        consent = any(
            item["kind"] == "cloud_transmission" and item["granted"] is True
            and item["actor_id"] == request.actor_id
            for item in info["consents"]
        )
        if not consent:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        java = reviewed_java
        if java is None:
            java = load_java_symbols(self._snapshots, approval)
        plan = build_approved_dag(
            approval, java, max_tokens=self._egress.max_prompt_tokens,
            measure_tokens=measure_context, effect_evidence_ids=effects,
        )
        manager = PatchManager(
            approval, self._provider, self._egress, cloud_consent=consent, limits=limits,
            protected_paths=protected_paths, reviewed_masks=dict(reviewed_masks or {}),
        )
        readable = {
            file.path for file in approval.bundle.files
            if source_allowed(file, protected_paths)
        }

        async def submit(job: Job, workspace: Path) -> PatchOutcome:
            sources = {
                path: (workspace / path).read_bytes()
                for path in set(job.read_paths) | set(job.write_paths)
                if path in readable
            }
            try:
                return PatchOutcome(draft=await manager.generate(job, sources))
            except GenerationFailed as error:
                raise WorkerRejected(PatchOutcome(
                    failure=error.failure, retry_after=error.retry_after,
                    http_status=error.http_status,
                )) from None
            except ContractViolation:
                raise WorkerRejected(PatchOutcome(Failure.INVALID_PATCH)) from None

        return await self._scheduler.run(plan, submit)
