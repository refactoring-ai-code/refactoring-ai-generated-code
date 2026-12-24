"""Build a server-side diff for one V0 Python callable, without executing user code."""

import ast
from difflib import unified_diff

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import SourceLocation
from backend.core.schemas.validation import ContractViolation

from .patch_scope import Limits, Source, source_allowed, validate_diff
from .providers import Failure, GenerationFailed


def _function(text: str, start: tuple[int, int], end: tuple[int, int]):
    tree = MetadataWrapper(cst.parse_module(text))
    for node, span in tree.resolve(PositionProvider).items():
        if (isinstance(node, cst.FunctionDef)
                and (span.start.line, span.start.column + 1) == start
                and (span.end.line, span.end.column + 1) == end):
            return tree, node
    raise ValueError("Unresolved function")


def _resolve(source: Source, location: SourceLocation, protected: tuple[str, ...]):
    original = source.eol.join((*source.lines, ""))
    if (not source_allowed(source.file, protected) or not source.file.path.endswith(".py")
            or (source.file.id, source.file.path) != (location.file_id, location.path)):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    try:
        left, right = source_offsets(location, original.encode())
        start = (location.start_line, location.start_column)
        before, target = _function(original, start, (location.end_line, location.end_column))
    except (ContractViolation, ValueError, cst.ParserSyntaxError, RecursionError):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED) from None
    span = slice(location.start_line - 1, location.end_line)
    if source.masked_lines[span] != source.lines[span]:
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    return original, left, right, before, target


def python_unit_source(source: Source, location: SourceLocation, protected: tuple[str, ...]):
    """Never transmit adjacent declarations or request reconstruction of masked lines."""
    original, left, right, _, _ = _resolve(source, location, protected)
    return original[left:right].replace("\r\n", "\n")


def python_unit_diff(
    source: Source, location: SourceLocation, replacement: str,
    protected: tuple[str, ...], limits: Limits = Limits(),
):
    """Require the entire parsed module outside the target body to stay identical."""
    original, left, right, before, target = _resolve(source, location, protected)
    start = (location.start_line, location.start_column)
    if not replacement or len(replacement) > limits.diff_bytes or "\r" in replacement:
        raise GenerationFailed(Failure.INVALID_PATCH)
    lines = replacement.split("\n")
    end = (start[0] + len(lines) - 1, (start[1] if len(lines) == 1 else 1) + len(lines[-1]))
    candidate = original[:left] + source.eol.join(lines) + original[right:]
    try:
        after, updated = _function(candidate, start, end)
        restored = after.module.deep_replace(updated.body, target.body)
        if not restored.deep_equals(before.module):
            raise ValueError
        # The candidate may neither introduce nor remove nested declarations.
        for text in (original, candidate):
            root = ast.parse(text)
            for node in ast.walk(root):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    node.lineno == start[0]
                    and any(isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                            for child in ast.walk(node) if child is not node)
                ):
                    raise ValueError
    except (ValueError, SyntaxError, cst.ParserSyntaxError, RecursionError, UnicodeError):
        raise GenerationFailed(Failure.INVALID_PATCH) from None
    alias = "source-0.py"
    diff = unified_diff(
        source.lines, candidate.split(source.eol)[:-1], "a/" + alias, "b/" + alias,
        n=1, lineterm="",
    )
    return validate_diff("\n".join(diff), {alias: source}, limits)
