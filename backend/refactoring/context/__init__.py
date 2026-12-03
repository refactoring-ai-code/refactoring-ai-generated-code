"""F09 source-bound Context Builder for trusted refactoring workers."""

from backend.storage.source_snapshots import SourceSnapshots

from .budget import TokenMeasure
from .builder import ContextResult, assemble_context
from .gate1 import load_approval, load_java_symbols


def build_gate1_context(
    snapshots: SourceSnapshots,
    *,
    actor_id: str,
    analysis_id: str,
    selection_id: str,
    finding_id: str,
    max_tokens: int,
    measure_tokens: TokenMeasure | None = None,
) -> ContextResult:
    approval = load_approval(
        snapshots, actor_id=actor_id, analysis_id=analysis_id, selection_id=selection_id
    )
    return assemble_context(
        approval,
        load_java_symbols(snapshots, approval),
        finding_id=finding_id,
        max_tokens=max_tokens,
        measure_tokens=measure_tokens,
    )
