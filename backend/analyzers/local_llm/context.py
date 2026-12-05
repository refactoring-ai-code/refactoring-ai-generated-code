"""Select and mask source-aligned excerpts from the existing CIR symbol graph."""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from hashlib import sha256

from backend.analyzers.security.pipeline import MASK, Scan
from backend.analyzers.security.snapshot import git_tree_id, identifier
from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import ContractBundle, Evidence, Finding, SourceLocation, Symbol
from backend.refactoring.context.graph import DependencyGraph, SymbolIndex

from .runtime import ReviewError

MAX_UNITS = 100
MAX_DEPENDENCIES = 40
MAX_SOURCE_CHARS = 96_000
SENSITIVE = re.compile(
    r"(?:-----BEGIN |-----END |\b(?:password|secret|api[_-]?key|access[_-]?token|"
    r"authorization|credential)[\w\"']*\s*[:=]|\b(?:gh[pousr]_|AKIA|sk-[A-Za-z0-9])|"
    r"[A-Za-z]:\\|/(?:home|Users|mnt|var|tmp)/)", re.IGNORECASE,
)


@dataclass(frozen=True)
class Excerpt:
    location: SourceLocation
    symbol_id: str
    text: str = field(repr=False)

    @property
    def last_line(self) -> int:
        loc = self.location
        return loc.end_line - int(loc.end_column == 1)

    def wire(self) -> dict:
        loc = self.location
        numbered_lines = list(zip(range(loc.start_line, self.last_line + 1),
                                  self.text.split("\n"), strict=False))
        return {
            "file_id": loc.file_id, "path": loc.path, "sha256": loc.file_sha256,
            "symbol_id": self.symbol_id, "start_line": loc.start_line,
            "start_column": loc.start_column, "end_line": loc.end_line,
            "end_column": loc.end_column, "lines": numbered_lines,
        }


@dataclass(frozen=True)
class Unit:
    id: str
    primary: Excerpt
    dependencies: tuple[Excerpt, ...]
    edges: tuple[dict, ...]
    missing: tuple[str, ...]
    parent_id: str | None = None

    @property
    def excerpts(self) -> tuple[Excerpt, ...]:
        return (self.primary, *self.dependencies)


class Context:
    def __init__(
        self, scan: Scan, bundle: ContractBundle, sources: Mapping[str, bytes],
        authorized_paths: frozenset[str], additional_masks: Mapping[str, frozenset[int]],
    ):
        self.scope = scan.bundle.scope
        self.sources = sources
        if (bundle.scope != self.scope or git_tree_id(sources) != self.scope.source_revision
                or not authorized_paths <= sources.keys() or not authorized_paths):
            raise ReviewError("SOURCE_SCOPE")
        for inventory in (bundle.files, scan.bundle.files):
            if {file.path: file.sha256 for file in inventory} != {
                path: sha256(raw).hexdigest() for path, raw in sources.items()
            }:
                raise ReviewError("SOURCE_SCOPE")
        self.files = {file.path: file for file in bundle.files}
        self.authorized = authorized_paths
        self.index = SymbolIndex(bundle)
        self.graph = DependencyGraph(bundle, self.index)
        self.masks = defaultdict(set, {
            path: set(lines) for path, lines in additional_masks.items()
        })
        self.withheld = set()
        locations = {r.id: r for r in scan.bundle.records if isinstance(r, SourceLocation)}
        self.proofs = {r.id: r for r in scan.bundle.records if isinstance(r, Evidence)}
        self.observations = defaultdict(list)
        for path in authorized_paths:
            inside_private_block = False
            for number, line in enumerate(sources[path].split(b"\n"), 1):
                if b"-----BEGIN " in line:
                    inside_private_block = True
                if inside_private_block:
                    self.masks[path].add(number)
                    if b"-----END " in line:
                        inside_private_block = False
        for finding in scan.bundle.records:
            if not isinstance(finding, Finding) or finding.classification != "SECURITY_REVIEW":
                continue
            for loc_id in finding.location_ids:
                loc = locations[loc_id]
                if loc.resolution != "RESOLVED":
                    if finding.tool.tool_id == "gitleaks":
                        self.withheld.add(loc.path)
                    continue
                last = loc.end_line - int(loc.end_column == 1)
                if finding.tool.tool_id == "gitleaks":
                    self.masks[loc.path].update(range(loc.start_line, last + 1))
                for evidence_id in finding.evidence_ids:
                    proof = self.proofs[evidence_id]
                    if proof.producer_kind == "DETERMINISTIC_TOOL" and loc_id in proof.location_ids:
                        self.observations[loc.path].append((loc.start_line, last, proof))

    def excerpt(self, loc: SourceLocation, symbol_id: str) -> Excerpt | None:
        file = self.files.get(loc.path)
        if (loc.resolution != "RESOLVED" or loc.path not in self.authorized
                or loc.path in self.withheld or SENSITIVE.search(loc.path)
                or file is None or file.is_symlink or loc.file_id != file.id
                or loc.file_sha256 != file.sha256):
            return None
        raw = self.sources[loc.path]
        first, last = source_offsets(loc, raw)
        text = raw.decode("utf-8")
        lines = text.replace("\r\n", "\n").split("\n")
        parts = text[first:last].replace("\r\n", "\n").split("\n")
        masked = []
        for offset, part in enumerate(parts, loc.start_line):
            masked.append(MASK if offset in self.masks[loc.path] or SENSITIVE.search(
                lines[offset - 1]) else part)
        return Excerpt(loc, symbol_id, "\n".join(masked))

    def location(self, symbol: Symbol) -> SourceLocation:
        return self.index.locations[symbol.location_id]

    def unit(self, excerpt: Excerpt, parent_id: str | None = None) -> Unit:
        deps, edges, missing = {}, [], []
        incident = self.graph.incident.get(excerpt.symbol_id, ())
        if parent_id is not None:
            incident = (*incident, *self.graph.incident.get(parent_id, ()))
        distinct = {edge.id: edge for edge in incident}
        for edge in sorted(distinct.values(), key=lambda item: item.id)[:MAX_DEPENDENCIES]:
            other = edge.to_symbol_id if edge.from_symbol_id in {
                excerpt.symbol_id, parent_id,
            } else edge.from_symbol_id
            if other == excerpt.symbol_id and self.graph.resolved(edge):
                continue
            reference = None
            if self.graph.resolved(edge):
                reference = self.excerpt(self.location(self.index.symbols[other]), other)
            if reference is None:
                missing.append(edge.id)
            else:
                deps[other] = reference
            edges.append({"id": edge.id, "symbol_id": other if reference else None,
                          "relationship": edge.relationship, "resolved": reference is not None})
        if len(distinct) > MAX_DEPENDENCIES:
            missing.append("DEPENDENCY_LIMIT")
        loc = excerpt.location
        unit_id = identifier("unit", self.scope.analysis_id, self.scope.run_id, excerpt.symbol_id,
                             str(loc.start_line), str(loc.start_column), str(loc.end_line),
                             str(loc.end_column))
        return Unit(unit_id, excerpt, tuple(deps.values()), tuple(edges), tuple(missing), parent_id)

    def evidence(self, excerpt: Excerpt, first: int, last: int) -> dict[str, Evidence]:
        return {proof.id: proof for start, end, proof in self.observations[excerpt.location.path]
                if start <= last and first <= end}

    def roots(self, symbol_ids: tuple[str, ...]) -> list[Unit]:
        result = []
        for symbol_id in dict.fromkeys(symbol_ids):
            symbol = self.index.symbols.get(symbol_id)
            if symbol is None or symbol.resolution != "RESOLVED":
                raise ReviewError("SYMBOL_UNAVAILABLE")
            excerpt = self.excerpt(self.location(symbol), symbol.id)
            if excerpt is None:
                raise ReviewError("SOURCE_UNAVAILABLE")
            result.append(self.unit(excerpt))
        return result

    def split(self, unit: Unit) -> list[Unit]:
        """Split at immediate declarations or Python AST statements, keeping the parent link."""
        loc = unit.primary.location
        raw = self.sources[loc.path]
        start, end = source_offsets(loc, raw)
        nested = []
        for symbol in self.index.by_file[loc.file_id]:
            child = self.location(symbol)
            if symbol.id == unit.primary.symbol_id or child.resolution != "RESOLVED":
                continue
            left, right = source_offsets(child, raw)
            if start <= left < right <= end and (left, right) != (start, end):
                nested.append((left, right, symbol.id, child))
        if nested:
            children = []
            cursor = start
            for left, right, symbol_id, child in sorted(nested, key=lambda row: (row[0], -row[1])):
                if left < cursor:
                    if right > cursor:
                        return []  # Crossing AST ranges cannot support a lossless split.
                    continue
                if left > cursor:
                    children.append(self._fragment(loc, unit.primary.symbol_id, cursor, left))
                children.append(self.excerpt(child, symbol_id))
                cursor = right
            if cursor < end:
                children.append(self._fragment(loc, unit.primary.symbol_id, cursor, end))
            return self._children(unit, children)

        if loc.path.endswith(".py"):
            return self._python_split(unit, start, end)
        return []

    def _fragment(self, loc, symbol_id, left, right) -> Excerpt | None:
        source = self.sources[loc.path].decode("utf-8")
        if not source[left:right].strip():
            return None
        start, end = source[:left], source[:right]
        fragment = loc.model_copy(update={
            "start_line": start.count("\n") + 1, "end_line": end.count("\n") + 1,
            "start_column": len(start.rsplit("\n", 1)[-1].removesuffix("\r")) + 1,
            "end_column": len(end.rsplit("\n", 1)[-1].removesuffix("\r")) + 1,
        })
        return self.excerpt(fragment, symbol_id)

    def _python_split(self, unit, start, end) -> list[Unit]:
        loc = unit.primary.location
        text = self.sources[loc.path].decode("utf-8")
        lines = text.splitlines(keepends=True)
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            return []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if node.lineno != loc.start_line or node.end_lineno != loc.end_line:
                continue
            boundaries = [start]
            for statement in node.body:
                line = lines[statement.lineno - 1]
                width = len(line.encode()[:statement.col_offset].decode())
                boundaries.append(sum(map(len, lines[:statement.lineno - 1])) + width)
            boundaries.append(end)
            if boundaries != sorted(set(boundaries)):
                return []
            children = [self._fragment(loc, unit.primary.symbol_id, left, right)
                        for left, right in zip(boundaries, boundaries[1:], strict=False)]
            return self._children(unit, children)
        return []

    def _children(self, unit: Unit, excerpts: list[Excerpt | None]) -> list[Unit]:
        # The parent declaration remains source-bound. Share its leading signature/header
        # with each fragment, without resending the parent body.
        header = excerpts[0] if excerpts and excerpts[0] is not None else None
        fragments = [item for item in excerpts if item is not None]
        if len(fragments) < 2 or len(fragments) > MAX_UNITS:
            return []
        children = []
        for excerpt in fragments:
            child = self.unit(excerpt, unit.primary.symbol_id)
            dependencies = {dep.symbol_id: dep for dep in (*unit.dependencies, *child.dependencies)}
            if header is not None and header is not excerpt:
                dependencies[header.symbol_id] = header
            edges = {edge["id"]: edge for edge in (*unit.edges, *child.edges)}
            children.append(replace(child, dependencies=tuple(dependencies.values()),
                                    edges=tuple(edges.values()),
                                    missing=tuple(dict.fromkeys((*unit.missing, *child.missing)))))
        return children
