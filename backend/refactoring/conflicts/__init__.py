"""Trusted Gate 1 planning and bounded execution of isolated refactoring work."""

from collections.abc import Iterable, Mapping

from backend.refactoring.context.budget import TokenMeasure
from backend.refactoring.context.gate1 import load_approval, load_java_symbols
from backend.storage.source_snapshots import SourceSnapshots

from .dag import Job, TaskDAG, build_approved_dag
from .scheduler import MAX_PARALLEL, JobResult, Scheduler, Status

__all__ = [
    "MAX_PARALLEL",
    "Job",
    "JobResult",
    "Scheduler",
    "Status",
    "TaskDAG",
    "build_approved_dag",
    "build_gate1_dag",
]


def build_gate1_dag(
    snapshots: SourceSnapshots,
    *,
    actor_id: str,
    analysis_id: str,
    selection_id: str,
    max_tokens: int,
    measure_tokens: TokenMeasure | None = None,
    effect_evidence_ids: Mapping[str, str] | None = None,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
) -> TaskDAG:
    approval = load_approval(
        snapshots, actor_id=actor_id, analysis_id=analysis_id, selection_id=selection_id
    )
    return build_approved_dag(
        approval,
        load_java_symbols(snapshots, approval),
        max_tokens=max_tokens,
        measure_tokens=measure_tokens,
        effect_evidence_ids=effect_evidence_ids,
        prerequisites=prerequisites,
    )
