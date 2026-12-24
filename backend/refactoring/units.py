"""Plan ADR 0008 jobs from trusted Gate 1 records, before provider dispatch."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import ContractBundle, Finding, IssueSelection, SourceLocation
from backend.core.schemas.validation import ContractViolation, check
from backend.refactoring.context.graph import SymbolIndex
from backend.refactoring.providers import Failure


@dataclass(frozen=True, slots=True)
class UnitPlan:
    finding_ids: tuple[str, ...]
    symbol_ids: tuple[str, ...]
    failure: Failure | None = None


def plan_units(
    catalog: ContractBundle,
    selection: IssueSelection,
    sources: Mapping[str, bytes],
    callable_ids: frozenset[str],
) -> tuple[UnitPlan, ...]:
    """Only adapter-confirmed callables qualify. CIR also contains class symbols."""
    records = {record.id: record for record in catalog.records}
    check(records.get(selection.id) == selection, "STALE_SELECTION", "selection_id")
    index = SymbolIndex(catalog)

    def resolve(location: SourceLocation) -> str | None:
        if location.resolution != "RESOLVED" or location.path not in sources:
            return None
        raw = sources[location.path]
        symbol = index.enclosing(location, raw)
        if symbol is None or symbol.id not in callable_ids:
            return None
        declaration = index.locations[symbol.location_id]
        if declaration.path != location.path:
            return None
        left, right = source_offsets(declaration, raw)
        # A finding spanning a nested declaration cannot authorize rewriting its parent.
        for other in index.by_file[location.file_id]:
            if other.id == symbol.id or other.id not in callable_ids:
                continue
            start, end = source_offsets(index.locations[other.location_id], raw)
            if left < start and end <= right:
                return None
        return symbol.id

    groups = defaultdict(list)
    blocked = []
    for identifier in sorted(selection.selected_finding_ids):
        finding = records.get(identifier)
        check(isinstance(finding, Finding), field="target_finding_id")
        try:
            targets = {resolve(index.locations[key]) for key in finding.location_ids}
        except (ContractViolation, KeyError):
            targets = {None}
        if not targets or None in targets:
            blocked.append(UnitPlan((identifier,), (), Failure.CONTEXT_REQUIRED))
        else:
            groups[tuple(sorted(targets))].append(identifier)
    return tuple(UnitPlan(tuple(ids), key) for key, ids in sorted(groups.items())) + tuple(blocked)
