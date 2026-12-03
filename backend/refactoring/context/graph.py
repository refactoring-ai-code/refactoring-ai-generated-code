"""Select source-bound symbols and their immediate CIR dependencies."""

from collections import defaultdict

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import ContractBundle, DependencyEdge, SourceLocation, Symbol


class SymbolIndex:
    def __init__(self, bundle: ContractBundle):
        self.locations = {
            record.id: record for record in bundle.records if isinstance(record, SourceLocation)
        }
        self.symbols = {
            record.id: record for record in bundle.records if isinstance(record, Symbol)
        }
        self.by_file: dict[str, list[Symbol]] = defaultdict(list)
        for symbol in self.symbols.values():
            location = self.locations[symbol.location_id]
            if location.file_id is not None:
                self.by_file[location.file_id].append(symbol)

    def enclosing(self, location: SourceLocation, source: bytes) -> Symbol | None:
        """Pick the unique innermost declaration by range, without matching by name."""
        start, end = source_offsets(location, source)
        candidates = []
        for symbol in self.by_file.get(location.file_id, ()):
            declaration = self.locations[symbol.location_id]
            if declaration.resolution == "RESOLVED":
                left, right = source_offsets(declaration, source)
                if left <= start and end <= right:
                    candidates.append((right - left, symbol))
        if not candidates:
            return None
        narrowest = min(width for width, _ in candidates)
        best = [symbol for width, symbol in candidates if width == narrowest]
        if len(best) != 1 or best[0].resolution != "RESOLVED":
            return None
        symbol = best[0]
        return symbol if location.symbol_id in (None, symbol.id) else None


class DependencyGraph:
    def __init__(self, bundle: ContractBundle, symbols: SymbolIndex):
        self.symbols = symbols
        self.incident: dict[str, list[DependencyEdge]] = defaultdict(list)
        for record in bundle.records:
            if isinstance(record, DependencyEdge):
                self.incident[record.from_symbol_id].append(record)
                if record.to_symbol_id not in (None, record.from_symbol_id):
                    self.incident[record.to_symbol_id].append(record)

    def resolved(self, edge: DependencyEdge) -> bool:
        symbols = self.symbols.symbols
        target = symbols.get(edge.to_symbol_id)
        return (
            edge.resolution == "RESOLVED"
            and edge.relationship != "UNKNOWN"
            and target is not None
            and target.resolution == "RESOLVED"
            and symbols[edge.from_symbol_id].resolution == "RESOLVED"
        )
