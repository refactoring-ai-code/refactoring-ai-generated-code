"""Resolve only lexical calls proven by LibCST within the same Python file."""

from dataclasses import dataclass, field
from hashlib import sha256

import libcst as cst
from libcst.metadata import CodeRange, MetadataWrapper, PositionProvider, ScopeProvider

from .records import Records


class _Nodes(cst.CSTVisitor):
    def __init__(self):
        self.definitions: list[cst.FunctionDef | cst.ClassDef] = []
        self.calls: list[cst.Call] = []

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        self.definitions.append(node)

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        self.definitions.append(node)

    def visit_Call(self, node: cst.Call) -> None:
        self.calls.append(node)


@dataclass
class SymbolRun:
    locations: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)
    resolved_symbols: int = 0
    references: int = 0
    resolved_references: int = 0


def _span(position: CodeRange | None) -> tuple | None:
    if position is None:
        return None
    return (
        position.start.line, position.start.column + 1, position.end.line, position.end.column + 1,
    )


def _callee(call: cst.Call, scopes, mapped) -> tuple[str | None, str | None]:
    name = call.func
    if not isinstance(name, cst.Name):
        return None, "attribute, expression or dynamically computed callable"
    scope = scopes.get(name)
    candidates = scope[name.value] if scope is not None else ()
    # Include all potential assignments, including later rebindings. A scope/provider's
    # candidate set alone does not establish that an access can see its declaration.
    if len(candidates) == 1:
        candidate, = candidates
        definition = getattr(candidate, "node", None)
        accesses = [item for item in scope.accesses[name] if item.node is name]
        if (isinstance(definition, cst.FunctionDef) and not definition.decorators
                and len(accesses) == 1 and accesses[0].referents == {candidate}):
            target = mapped.get(definition)
            if target is not None:
                return target, None
    return None, "no unique undecorated function binding is verified in this file"


def collect_symbols(records: Records, path: str, result: SymbolRun) -> dict:
    """Collect definitions and call sites without importing any source module."""
    try:
        wrapper = MetadataWrapper(cst.parse_module(records.sources[path]))
        positions = wrapper.resolve(PositionProvider)
        scopes = wrapper.resolve(ScopeProvider)
        nodes = _Nodes()
        wrapper.visit(nodes)
    except (cst.ParserSyntaxError, cst.CSTValidationError, LookupError, RecursionError, ValueError):
        return {
            "status": "UNAVAILABLE", "reason": "LibCST syntax or scope analysis did not complete",
            "unresolved_references": [],
        }

    encoding = wrapper.module.encoding
    utf8 = encoding == "utf-8"
    evidence_id = records.id("evidence", "symbols")
    mapped = {}

    def add_symbol(name, position, key, signature=None, public=None):
        identifier = records.id("symbol", *key)
        location = records.location(path, _span(position) if utf8 else None, key, identifier)
        records.add(
            "Symbol", identifier, language="PYTHON", name=name[:300], signature=signature,
            public_api=public, location_id=location["id"], resolution=location["resolution"],
            reason=location["reason"], evidence_ids=[evidence_id],
        )
        result.symbols.append(identifier)
        result.locations.append(location["id"])
        result.resolved_symbols += location["resolution"] == "RESOLVED"
        return identifier, location["resolution"] == "RESOLVED"

    for index, node in enumerate(nodes.definitions):
        callable_node = isinstance(node, cst.FunctionDef)
        signature = None
        public = None
        if callable_node:
            # Keep literal defaults and annotations out of the public symbol catalog.
            stub = node.with_changes(body=cst.SimpleStatementSuite([cst.Pass()]), leading_lines=())
            header = wrapper.module.code_for_node(stub)
            signature = node.name.value[:300] + "#" + sha256(header.encode()).hexdigest()
            if not node.decorators and not node.name.value.startswith("_"):
                public = True
        identifier, resolved = add_symbol(
            node.name.value, positions.get(node if callable_node else node.name),
            ("declaration", path, index), signature, public,
        )
        mapped[node] = (identifier, resolved)

    targets = {node: sid for node, (sid, ok) in mapped.items() if ok}
    module_id = None
    unresolved = []
    for index, call in enumerate(nodes.calls):
        result.references += 1
        call_scope = scopes.get(call)
        owner = mapped.get(getattr(call_scope, "node", None))
        if owner is None:
            if module_id is None:
                statement = wrapper.module.body[0]
                module_id, _ = add_symbol("<module>", positions.get(statement), ("module", path))
            owner = module_id, True
        target, reason = _callee(call, scopes, targets)
        key = ("call", path, index)
        location = records.location(path, _span(positions.get(call.func)) if utf8 else None, key)
        if location["resolution"] != "RESOLVED":
            target, reason = None, location["reason"]
        location["symbol_id"] = target
        result.locations.append(location["id"])
        result.resolved_references += target is not None
        records.add(
            "DependencyEdge", records.id("dependency", *key), from_symbol_id=owner[0],
            to_symbol_id=target, relationship="CALL",
            resolution="RESOLVED" if target else "UNRESOLVED", reason=reason,
            evidence_ids=[evidence_id],
        )
        if reason:
            unresolved.append({"location_id": location["id"], "reason": reason})
    return {
        "status": "COMPLETED", "reason": None, "declarations": len(nodes.definitions),
        "references": len(nodes.calls), "unresolved_references": unresolved,
    }
