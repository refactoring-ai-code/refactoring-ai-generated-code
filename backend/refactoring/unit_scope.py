"""Extract approved callable ranges and admit only bounded body replacements."""

import re
from difflib import unified_diff
from hashlib import sha256

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import SourceLocation
from backend.core.schemas.validation import ContractViolation

from .patch_scope import Limits, Source, source_allowed, validate_diff
from .providers import Failure, GenerationFailed
from .python_unit import python_unit_diff, python_unit_source

# A conservative subset for braced languages. Keep declarations, comments,
# literals, and block boundaries byte-identical. No lexical fallback to a file.
_EXPRESSION = re.compile(
    r"([ \t]*)(return|if|while)([ \t(][\w .,!<>=+*/%&|?:()\t-]*?)(;|[ \t]*\{)?[ \t]*"
)
_FORBIDDEN = re.compile(
    r"//|/\*|\*/|=>|:=|(?<![!=<>])=(?!=)|\+\+|--|"
    r"\b(?:class|interface|struct|enum|function|func|def|var|let|const|new|using|typedef|auto)\b"
)
_SUFFIXES = (".java", ".js", ".jsx", ".ts", ".tsx", ".cs", ".go", ".cpp", ".cc", ".cxx", ".hpp")


def unit_source(source: Source, location: SourceLocation, protected: tuple[str, ...]) -> str:
    if source.file.path.endswith(".py"):
        return python_unit_source(source, location, protected)
    if (not source_allowed(source.file, protected)
            or not source.file.path.endswith(_SUFFIXES)
            or (location.file_id, location.path) != (source.file.id, source.file.path)):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    raw = source.eol.join((*source.lines, ""))
    try:
        left, right = source_offsets(location, raw.encode())
    except ContractViolation:
        raise GenerationFailed(Failure.CONTEXT_REQUIRED) from None
    span = slice(location.start_line - 1, location.end_line)
    unit = raw[left:right].replace("\r\n", "\n")
    header, _, body = unit.partition("{")
    if (source.lines[span] != source.masked_lines[span] or "(" not in header
            or ")" not in header or not body.endswith("}") or ";" in header
            or re.search(r"\b(?:class|interface|enum|struct|namespace)\b", header)):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    return unit


def _editable(line: str):
    match = _EXPRESSION.fullmatch(line)
    if not match or _FORBIDDEN.search(line) or not line.isascii():
        raise GenerationFailed(Failure.INVALID_PATCH)
    indent, keyword, expression, suffix = match.groups()
    if (not expression.strip() or re.search(r"\w\s+\w", expression)
            or expression.count("(") != expression.count(")")):
        raise GenerationFailed(Failure.INVALID_PATCH)
    return indent, keyword, suffix


def unit_diff(
    source: Source, location: SourceLocation, replacement: str,
    protected: tuple[str, ...], limits: Limits,
):
    if source.file.path.endswith(".py"):
        return python_unit_diff(source, location, replacement, protected, limits)
    original = unit_source(source, location, protected)
    header, _, old = original.partition("{")
    new_header, _, new = replacement.partition("{")
    if (not new.endswith("}") or header != new_header or "\r" in replacement
            or len(replacement) > limits.diff_bytes or new.count("\n") != old.count("\n")):
        raise GenerationFailed(Failure.INVALID_PATCH)
    for before, after in zip(old[:-1].split("\n"), new[:-1].split("\n"), strict=True):
        if (source.file.path.endswith((".ts", ".js", ".tsx", ".jsx"))
                and before.strip() == "debugger;" and not after.strip()):
            continue
        if (source.file.path.endswith((".cs", ".java")) and not after.strip()
                and re.fullmatch(r"\s*int [a-zA-Z_]\w* = [0-9]+;", before)):
            continue
        if before != after and _editable(before) != _editable(after):
            raise GenerationFailed(Failure.INVALID_PATCH)
    text = source.eol.join((*source.lines, ""))
    left, right = source_offsets(location, text.encode())
    candidate = text[:left] + replacement.replace("\n", source.eol) + text[right:]
    alias = "source-0." + source.file.path.rsplit(".", 1)[1]
    # Diff only the affected lines. Identical lines elsewhere must not relocate an edit.
    lines = candidate.split(source.eol)[:-1]
    pairs = zip(source.lines, source.masked_lines, lines, strict=True)
    updated = [masked if previous == line else line for previous, masked, line in pairs]
    diff = unified_diff(
        source.masked_lines, updated, "a/" + alias, "b/" + alias, n=1, lineterm="",
    )
    rendered, changes = validate_diff("\n".join(diff), {alias: source}, limits)
    if changes[0].after_sha256 != sha256(candidate.encode()).hexdigest():
        raise GenerationFailed(Failure.INVALID_PATCH)
    return rendered, changes
