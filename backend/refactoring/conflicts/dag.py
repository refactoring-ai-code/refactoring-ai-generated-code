"""Build a deterministic task DAG from a single authorized Gate 1 selection."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256

from backend.core.schemas.models import ContractBundle, IssueSelection
from backend.core.schemas.validation import canonical_sha256, check
from backend.refactoring.context.budget import TokenMeasure
from backend.refactoring.context.builder import ContextResult, assemble_context
from backend.refactoring.context.gate1 import ApprovedSelection

from .footprint import Footprint, context_footprint


@dataclass(frozen=True, slots=True)
class Job:
    id: str
    finding_id: str
    input_sha256: str
    requires: tuple[str, ...]
    ordered_after: tuple[str, ...]
    read_paths: tuple[str, ...] = field(repr=False)
    write_paths: tuple[str, ...] = field(repr=False)
    masked_payload: bytes | None = field(repr=False)


@dataclass(frozen=True, slots=True, repr=False)
class TaskDAG:
    jobs: tuple[Job, ...]
    actor_id: str
    analysis_id: str
    selection_id: str
    approval_ref: str
    selection_fingerprint: str
    scope_sha256: str
    run_id: str
    version_id: str
    baseline_sha256: str


def _job(
    context: ContextResult,
    footprint: Footprint,
    selection: IssueSelection,
    requires: tuple[str, ...],
    ordered_after: tuple[str, ...],
) -> Job:
    package = context.package
    job_id = "job:" + canonical_sha256(
        [package.scope.run_id, selection.id, package.target_finding_id]
    )
    payload = context.masked_payload if footprint.known else None
    layout = {
        "read": [file.model_dump(mode="json") for file in context.read_files],
        "write": [file.model_dump(mode="json") for file in context.write_files],
        "related_reads": sorted(footprint.reads),
        "related_writes": sorted(footprint.writes),
        "contracts": [list(contract) for contract in sorted(footprint.contracts)],
        "known": footprint.known,
    }
    input_sha256 = canonical_sha256(
        {
            "version": "F09-SCHED:1",
            "job_id": job_id,
            "approval_ref": selection.approval_ref,
            "selection_sha256": selection.fingerprint,
            "context": package.model_dump(mode="json", exclude={"id", "recorded_at"}),
            "masked_payload_sha256": None if payload is None else sha256(payload).hexdigest(),
            "layout": layout,
            "requires": list(requires),
            "ordered_after": list(ordered_after),
        }
    )
    return Job(
        job_id,
        package.target_finding_id,
        input_sha256,
        requires,
        ordered_after,
        tuple(file.path for file in context.read_files),
        tuple(file.path for file in context.write_files),
        payload,
    )


def build_approved_dag(
    approval: ApprovedSelection,
    java: ContractBundle | None,
    *,
    max_tokens: int,
    measure_tokens: TokenMeasure | None = None,
    effect_evidence_ids: Mapping[str, str] | None = None,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
) -> TaskDAG:
    """Trusted entry point when independently reviewed effect evidence is available."""
    selection = approval.selection
    targets = tuple(selection.selected_finding_ids)
    target_set = set(targets)
    check(bool(targets) and len(target_set) == len(targets), field="selected_finding_ids")
    prerequisites = prerequisites or {}
    effect_evidence_ids = effect_evidence_ids or {}
    check(
        set(prerequisites) | set(effect_evidence_ids) <= target_set,
        "FORBIDDEN_SCOPE",
        "target_finding_id",
    )
    required = {target: tuple(sorted(set(prerequisites.get(target, ())))) for target in targets}
    check(
        all(target_set.issuperset(needs) for needs in required.values()),
        "FORBIDDEN_SCOPE",
        "prerequisites",
    )
    try:
        order = tuple(TopologicalSorter(required).static_order())
    except CycleError:
        raise ValueError("Refactoring task prerequisites contain a cycle.") from None

    jobs: list[Job] = []
    earlier: list[tuple[Job, Footprint]] = []
    for finding_id in order:
        context = assemble_context(
            approval,
            java,
            finding_id=finding_id,
            max_tokens=max_tokens,
            measure_tokens=measure_tokens,
            effect_evidence_id=effect_evidence_ids.get(finding_id),
        )
        footprint = context_footprint(context)
        ordered_after = tuple(
            job.finding_id for job, previous in earlier if footprint.conflicts_with(previous)
        )
        job = _job(context, footprint, selection, required[finding_id], ordered_after)
        jobs.append(job)
        earlier.append((job, footprint))

    scope = approval.bundle.scope
    return TaskDAG(
        tuple(jobs),
        selection.actor_id,
        scope.analysis_id,
        selection.id,
        selection.approval_ref,
        selection.fingerprint,
        canonical_sha256(scope.model_dump(mode="json")),
        scope.run_id,
        scope.version_id,
        scope.baseline_sha256,
    )
