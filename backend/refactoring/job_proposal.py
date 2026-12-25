"""Build unvalidated v2 derivatives from exact, independently approved V0 ranges."""

import ast
import json
from difflib import unified_diff
from hashlib import sha256

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import Finding, ToolProvenance
from backend.core.schemas.patch_jobs import VERSION, Deterministic, Generated, Proposal, Target
from backend.core.schemas.validation import PatchPolicy, canonical_sha256, check
from backend.language_adapters.python.quality import _ARGS, _VERSION, _invoke

from .context.graph import SymbolIndex
from .patch_manager import _record_masks
from .patch_scope import Limits, redact_source, source_allowed, validate_diff
from .providers import Failure, GenerationFailed
from .unit_scope import unit_diff


def _unused_import(source, location, finding):
    """Accept only Ruff's safe edit of a standalone top-level import."""
    line = location.start_line
    if (
        finding.rule_id != "F401"
        or finding.tool.tool_id != "ruff"
        or finding.tool.version != "0.17.4"
        or not source.file.path.endswith(".py")
        or source.file.path.endswith("__init__.py")
        or location.end_line != line
        or source.lines[line - 1] != source.masked_lines[line - 1]
    ):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    raw = source.eol.join((*source.lines, "")).encode()
    statement = source.lines[line - 1]
    if not any(
        isinstance(node, (ast.Import, ast.ImportFrom))
        and len(node.names) == 1
        and node.lineno == node.end_lineno == line
        and node.col_offset == 0
        and node.end_col_offset == len(statement.encode())
        for node in ast.parse(raw).body
    ):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    version = _invoke(("--version",), 5)
    match = _VERSION.fullmatch(version.stdout.decode("ascii").strip())
    if version.returncode or not match or match[1] != finding.tool.version:
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    result = _invoke(_ARGS, 20, source=raw)
    expected = [
        {
            "content": "",
            "location": {"row": line, "column": 1},
            "end_location": {"row": line + 1, "column": 1},
        }
    ]
    if result.returncode != 1 or not any(
        row["code"] == "F401"
        and row["location"] == {"row": line, "column": location.start_column}
        and row["end_location"] == {"row": line, "column": location.end_column}
        and row.get("fix")
        and row["fix"]["applicability"] == "safe"
        and row["fix"]["edits"] == expected
        for row in json.loads(result.stdout)
    ):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    start = sum(len(s) + len(source.eol) for s in source.lines[: line - 1])
    origin = Deterministic(
        kind="TOOL",
        rule="F401",
        tool=ToolProvenance(
            tool_id="ruff",
            version=match[1],
            version_reason=None,
            config_sha256=canonical_sha256(list(_ARGS)),
            config_reason=None,
        ),
    )
    return start, start + len(statement) + len(source.eol), origin


def _file_expression(raw, loc, replacement):
    if not replacement or len(replacement) > 1024 or not replacement.isascii():
        raise GenerationFailed(Failure.INVALID_PATCH)
    line = raw.decode().split("\n")[loc.start_line - 1]
    if not line.isascii() or any(ch in replacement for ch in "\n\r#;"):
        raise GenerationFailed(Failure.INVALID_PATCH)
    try:
        expression = ast.parse(replacement, mode="eval")
        permitted = (
            ast.Expression,
            ast.Load,
            ast.Name,
            ast.Constant,
            ast.UnaryOp,
            ast.USub,
            ast.UAdd,
            ast.Not,
            ast.BoolOp,
            ast.And,
            ast.Or,
            ast.BinOp,
            ast.Add,
            ast.Sub,
            ast.Mult,
        )
        if not all(isinstance(n, permitted) for n in ast.walk(expression)):
            raise ValueError
        before = ast.parse(raw)
        for node in before.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.lineno == node.end_lineno == loc.start_line
                and node.value.col_offset + 1 == loc.start_column
                and node.value.end_col_offset + 1 == loc.end_column
            ):
                left, right = source_offsets(loc, raw)
                text = raw.decode()
                after = ast.parse(text[:left] + replacement + text[right:])
                node.value = expression.body
                if ast.dump(before) == ast.dump(after):
                    return
    except (SyntaxError, ValueError, RecursionError):
        pass
    raise GenerationFailed(Failure.INVALID_PATCH)


def _build(approval, finding_id, *, negotiated, masks, model=None, replacements=None,
           limits=Limits()):
    """Atomically admit a tool correction or a complete set of worker model replies."""
    if negotiated != VERSION:
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    bundle, selection = approval.bundle, approval.selection
    records = {r.id: r for r in bundle.records}
    finding = records.get(finding_id)
    check(
        records.get(selection.id) == selection
        and selection.eligibility == "ELIGIBLE"
        and finding_id in selection.selected_finding_ids
        and isinstance(finding, Finding)
        and finding.classification == "QUALITY_REFACTOR"
        and finding.status == "OPEN"
        and finding.eligibility == "ELIGIBLE"
        and finding.scope == selection.scope == bundle.scope,
        "STALE_SELECTION",
        "finding_id",
    )
    index = SymbolIndex(bundle)
    files = {item.path: item for item in bundle.files}
    protected = PatchPolicy(bundle.scope, (), (), ()).protected_paths
    targets, edits, sources = {}, {}, {}
    masks = _record_masks(records, set(files), masks)
    for identifier in finding.location_ids:
        loc = index.locations.get(identifier)
        if (
            not loc
            or loc.resolution != "RESOLVED"
            or loc.path not in files
            or loc.path not in approval.sources
        ):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        path = loc.path
        raw = approval.sources[path]
        file = files[path]
        if loc.file_id != file.id or not source_allowed(file, protected):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        source = sources[path] = redact_source(file, raw, frozenset(masks.get(path, ())))
        symbol = index.enclosing(loc, raw)
        if model is None:
            if replacements is not None or len(finding.location_ids) != 1 or symbol is not None:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            start, end, origin = _unused_import(source, loc, finding)
            replacement = ""
        elif not symbol:
            if finding.rule_id == "F401":
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            # A non-tool file edit only replaces an exact module-level RHS expression.
            if (
                not path.endswith(".py")
                or len(finding.location_ids) != 1
                or not replacements
                or loc.id not in replacements
                or loc.start_line != loc.end_line
                or source.lines[loc.start_line - 1] != source.masked_lines[loc.start_line - 1]
            ):
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            start, end = source_offsets(loc, raw)
            replacement = replacements[loc.id]
            _file_expression(raw, loc, replacement)
            origin = Generated(kind="MODEL", model=model)
        else:
            if not replacements or symbol.id not in replacements:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            loc = index.locations[symbol.location_id]
            start, end = source_offsets(loc, raw)
            replacement = replacements[symbol.id]
            unit_diff(source, loc, replacement, protected, limits)
            if replacement.replace("\n", source.eol) == raw.decode()[start:end]:
                raise GenerationFailed(Failure.INVALID_PATCH)
            replacement = replacement.replace("\n", source.eol)
            origin = Generated(kind="MODEL", model=model)
        targets[loc.id] = Target(
            location_id=loc.id,
            symbol_id=symbol.id if symbol else None,
            path=path,
            file_sha256=file.sha256,
            start=start,
            end=end,
        )
        edits[loc.id] = replacement
    ordered = sorted(targets.values(), key=lambda t: (t.path, t.start))
    if not ordered or (
        model and set(replacements) != {t.symbol_id or t.location_id for t in ordered}
    ):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    chunks, hashes, allowed = [], {}, {}
    for number, path in enumerate(sorted(sources)):
        source = sources[path]
        updated = approval.sources[path].decode()
        cursor = len(updated)
        for target in reversed(ordered):
            if target.path != path:
                continue
            if target.end > cursor:
                raise GenerationFailed(Failure.INVALID_PATCH)
            cursor = target.start
            updated = updated[:cursor] + edits[target.location_id] + updated[target.end :]
        alias = "source-" + str(number) + "." + path.rsplit(".", 1)[-1]
        allowed[alias] = source
        hashes[path] = sha256(updated.encode()).hexdigest()
        chunks.extend(
            unified_diff(
                source.lines,
                updated.split(source.eol)[:-1],
                "a/" + alias,
                "b/" + alias,
                n=1,
                lineterm="",
            )
        )
    diff, changes = validate_diff("\n".join(chunks), allowed, limits)
    if hashes != {c.path: c.after_sha256 for c in changes}:
        raise GenerationFailed(Failure.INVALID_PATCH)
    return Proposal(
        schema_version=VERSION,
        scope=bundle.scope,
        selection_id=selection.id,
        job_id="job:" + canonical_sha256(["F15", selection.id, [finding_id]]),
        finding_ids=[finding_id],
        targets=ordered,
        origin=origin,
        diff_sha256=sha256(diff).hexdigest(),
    ), diff, changes


def propose(approval, finding_id, *, negotiated, masks, model=None, replacements=None):
    job, diff, _ = _build(approval, finding_id, negotiated=negotiated, masks=masks,
                          model=model, replacements=replacements)
    return job, diff


def tool_correction(approval, finding_id, masks):
    from subprocess import TimeoutExpired

    try:
        return _build(approval, finding_id, negotiated=VERSION, masks=masks)
    except (OSError, ValueError, SyntaxError, RecursionError, TimeoutExpired,
            TypeError, KeyError, IndexError):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED) from None
