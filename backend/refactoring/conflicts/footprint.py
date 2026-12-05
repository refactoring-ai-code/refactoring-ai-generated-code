"""Conservative scheduling dependencies over trusted CIR and file scopes."""

from collections import deque
from dataclasses import dataclass

from backend.core.schemas.models import Evidence
from backend.refactoring.context.builder import ContextResult
from backend.refactoring.context.graph import DependencyGraph, SymbolIndex


@dataclass(frozen=True, slots=True)
class Footprint:
    reads: frozenset[str]
    writes: frozenset[str]
    contracts: frozenset[tuple[str, str]]
    known: bool

    def conflicts_with(self, other: "Footprint") -> bool:
        return (
            not self.known
            or not other.known
            or not self.writes.isdisjoint(other.reads | other.writes)
            or not other.writes.isdisjoint(self.reads)
            or not self.contracts.isdisjoint(other.contracts)
        )


def context_footprint(context: ContextResult) -> Footprint:
    package = context.package
    reads = {file.path for file in context.read_files}
    writes = {file.path for file in context.write_files}
    contracts = set()
    if package.completeness != "COMPLETE" or context.masked_payload is None:
        return Footprint(frozenset(reads), frozenset(writes), frozenset(), False)

    index = SymbolIndex(context.catalog)
    graph = DependencyGraph(context.catalog, index)
    verified = {
        record.id
        for record in context.catalog.records
        if isinstance(record, Evidence)
        and record.verification == "VERIFIED"
        and record.producer_kind != "LLM"
        and record.subject_sha256 == package.subject_sha256
    }
    # The patch worker may touch any declaration in an approved write file.
    # Include its related contracts even when they are outside the masked package.
    write_ids = {file.id for file in context.write_files}
    pending = deque(symbol.id for file in write_ids for symbol in index.by_file[file])
    if package.target_symbol_id is not None:
        pending.append(package.target_symbol_id)
    visited_symbols = set()
    visited_edges = set()
    known = bool(pending)
    while pending:
        symbol_id = pending.popleft()
        if symbol_id in visited_symbols:
            continue
        visited_symbols.add(symbol_id)
        symbol = index.symbols[symbol_id]
        location = index.locations[symbol.location_id]
        if (
            symbol.resolution != "RESOLVED"
            or location.resolution != "RESOLVED"
            or symbol.signature is None
            or symbol.public_api is None
            or not verified.intersection(symbol.evidence_ids)
        ):
            known = False
            continue
        reads.add(location.path)
        if symbol.public_api:
            contracts.add((symbol.language, symbol.signature))
        for edge in graph.incident.get(symbol_id, ()):
            if edge.id in visited_edges:
                continue
            visited_edges.add(edge.id)
            if not graph.resolved(edge) or not verified.intersection(edge.evidence_ids):
                known = False
                continue
            target = index.symbols[edge.to_symbol_id]
            if edge.relationship == "WRITE":
                target_location = index.locations[target.location_id]
                if target_location.resolution == "RESOLVED":
                    writes.add(target_location.path)
                else:
                    known = False
            pending.extend((edge.from_symbol_id, target.id))

    return Footprint(frozenset(reads), frozenset(writes), frozenset(contracts), known)
