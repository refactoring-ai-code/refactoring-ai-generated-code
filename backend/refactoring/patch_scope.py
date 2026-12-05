"""Parse a limited unified-diff dialect against the exact approved source bytes."""

import re
from dataclasses import dataclass
from hashlib import sha256

from backend.analyzers.local_llm.context import SENSITIVE
from backend.analyzers.security.pipeline import MASK
from backend.core.schemas.models import ChangedFile, FileIdentity
from backend.core.schemas.validation import path_matches

from .providers import Failure, GenerationFailed

_SOURCE_SUFFIXES = frozenset({
    ".java", ".py", ".js", ".jsx", ".ts", ".tsx", ".cs", ".go",
    ".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx",
})
_PROTECTED_PARTS = frozenset({
    ".git", ".github", ".agents", "test", "tests", "__tests__", "testdata", "test-data",
    "fixtures", "characterization", "rules", "rulesets", "rule-sets", "frozen", "v0",
    "original-ai-code",
})
_TEST_NAME = re.compile(r"(?:^test_|(?:^|[._-])(?:test|tests|spec)$)")
_HUNK = re.compile(
    r"@@ -([0-9]{1,7})(?:,([0-9]{1,7}))? \+([0-9]{1,7})(?:,([0-9]{1,7}))?"
    r" @@(?: [^\x00-\x1f]*)?"
)
_INDEX = re.compile(r"index [0-9a-f]{4,64}\.\.[0-9a-f]{4,64}(?: 100644)?")


@dataclass(frozen=True, slots=True, repr=False)
class Source:
    file: FileIdentity
    lines: tuple[str, ...]
    masked_lines: tuple[str, ...]
    eol: str


@dataclass(frozen=True, slots=True)
class Limits:
    files: int = 2
    changed_lines: int = 60
    diff_bytes: int = 12_000

    def __post_init__(self):
        for value, maximum in (
            (self.files, 6), (self.changed_lines, 200), (self.diff_bytes, 48_000),
        ):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError("Patch scope exceeds the generator limits.")


def source_allowed(file: FileIdentity, protected: tuple[str, ...]) -> bool:
    path = file.path.casefold()
    parts = path.split("/")
    stem, separator, extension = parts[-1].rpartition(".")
    return (
        not (file.frozen or file.is_symlink or file.protected_test)
        and separator == "." and "." + extension in _SOURCE_SUFFIXES
        and not _PROTECTED_PARTS.intersection(parts)
        and not path_matches(path, tuple(item.casefold() for item in protected))
        and not _TEST_NAME.search(stem)
        and not file.path.rsplit("/", 1)[-1].rpartition(".")[0].endswith(
            ("Test", "Tests", "Spec", "TestCase"),
        )
        and stem not in {"conftest", "checkstyle", "pmd", "semgrep", "gitleaks"}
        and not any(part.startswith(".") for part in parts)
    )


def redact_source(file: FileIdentity, raw: bytes, extra_masks: frozenset[int]) -> Source:
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        raise GenerationFailed(Failure.CONTEXT_REQUIRED) from None
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = tuple(text.split(eol)[:-1])
    if (
        not text.endswith(eol) or not lines or "\x00" in text or len(text) > 48_000
        or any("\r" in line or "\n" in line for line in lines)
        or sha256(raw).hexdigest() != file.sha256
    ):
        raise GenerationFailed(Failure.CONTEXT_REQUIRED)
    inside_block = False
    masked = []
    for number, line in enumerate(lines, 1):
        inside_block |= "-----BEGIN " in line
        sensitive = (
            inside_block or number in extra_masks or SENSITIVE.search(line)
            or MASK in line or re.search(r"\b(?:gsk_|glpat-|xox[baprs]-)\w+", line)
        )
        masked.append(MASK if sensitive else line)
        if "-----END " in line:
            inside_block = False
    return Source(file, lines, tuple(masked), eol)


def _hunk(
    records: list[str], index: int, source: Source, cursor: int, output: list[str],
) -> tuple[int, int, int, int, int]:
    header = _HUNK.fullmatch(records[index])
    if not header:
        raise GenerationFailed(Failure.INVALID_PATCH)
    old_start, old_count, new_start, new_count = (
        int(value) if value is not None else 1 for value in header.groups()
    )
    old_position = old_start - int(old_count > 0)
    new_position = new_start - int(new_count > 0)
    if (
        not cursor <= old_position <= len(source.lines)
        or new_position != len(output) + old_position - cursor
        or old_count + new_count == 0
    ):
        raise GenerationFailed(Failure.INVALID_PATCH)

    output.extend(source.lines[cursor:old_position])
    index += 1
    changed = 0
    cursor = old_position
    while old_count or new_count:
        line = records[index] if index < len(records) else ""
        if not line or "\x00" in line or (MASK in line and not line.startswith(" ")):
            raise GenerationFailed(Failure.INVALID_PATCH)
        action, value = line[0], line[1:]
        if action not in (" ", "-", "+"):
            raise GenerationFailed(Failure.INVALID_PATCH)
        if action != "+":
            if (
                old_count < 1 or cursor >= len(source.lines)
                or value != source.masked_lines[cursor]
            ):
                raise GenerationFailed(Failure.INVALID_PATCH)
            cursor += 1
            old_count -= 1
        if action != "-":
            if new_count < 1 or (action == "+" and SENSITIVE.search(value)):
                raise GenerationFailed(Failure.INVALID_PATCH)
            output.append(source.lines[cursor - 1] if action == " " else value)
            new_count -= 1
        changed += action != " "
        index += 1
    if not changed:
        raise GenerationFailed(Failure.INVALID_PATCH)
    return index, cursor, changed, old_position, new_position


def _render_hunk(
    body: list[str], source: Source, old_start: int, new_start: int, previous_end: int,
) -> tuple[list[str], int]:
    """Normalize provider formatting without copying a masked line into the artifact."""
    first_edit = next(i for i, line in enumerate(body) if not line.startswith(" "))
    last_edit = len(body) - 1 - next(
        i for i, line in enumerate(reversed(body)) if not line.startswith(" ")
    )
    start = max((i + 1 for i in range(first_edit) if MASK in body[i]), default=0)
    end = next(
        (i for i in range(last_edit + 1, len(body)) if MASK in body[i]), len(body),
    )
    visible = body[start:end]
    old_start += start
    new_start += start
    if old_start < previous_end or any(MASK in line for line in visible):
        raise GenerationFailed(Failure.INVALID_PATCH)
    old_count = sum(not line.startswith("+") for line in visible)
    new_count = sum(not line.startswith("-") for line in visible)
    old_end = old_start + old_count
    # Git treats a hunk with missing leading or trailing context as anchored to
    # the corresponding file boundary. Supply both anchors for interior changes.
    if old_start and not visible[0].startswith(" "):
        if old_start <= previous_end or source.masked_lines[old_start - 1] == MASK:
            raise GenerationFailed(Failure.INVALID_PATCH)
        visible.insert(0, " " + source.lines[old_start - 1])
        old_start -= 1
        new_start -= 1
        old_count += 1
        new_count += 1
    if old_end < len(source.lines) and not visible[-1].startswith(" "):
        if source.masked_lines[old_end] == MASK:
            raise GenerationFailed(Failure.INVALID_PATCH)
        visible.append(" " + source.lines[old_end])
        old_count += 1
        new_count += 1
    if not any(line.startswith(" ") for line in visible):
        raise GenerationFailed(Failure.INVALID_PATCH)
    header = f"@@ -{old_start + 1},{old_count} +{new_start + 1},{new_count} @@"
    return [header + "\n", *(line + source.eol for line in visible)], old_start + old_count

def validate_diff(
    diff: str, allowed: dict[str, Source], limits: Limits,
) -> tuple[bytes, list[ChangedFile]]:
    """Return a canonical local diff and hashes derived from V0 and the admitted hunks."""
    try:
        diff_size = len(diff.encode("utf-8"))
    except UnicodeError:
        raise GenerationFailed(Failure.INVALID_PATCH) from None
    if "\r" in diff or diff_size > limits.diff_bytes:
        raise GenerationFailed(Failure.INVALID_PATCH)
    records = diff.removesuffix("\n").split("\n")
    index = changed_lines = 0
    changes, canonical, seen = [], [], set()
    while index < len(records):
        git_header = None
        if records[index].startswith("diff --git "):
            git_header = records[index]
            index += 1
            if index < len(records) and _INDEX.fullmatch(records[index]):
                index += 1
            if index >= len(records):
                raise GenerationFailed(Failure.INVALID_PATCH)
        alias = records[index].removeprefix("--- a/")
        if git_header is not None and git_header != f"diff --git a/{alias} b/{alias}":
            raise GenerationFailed(Failure.INVALID_PATCH)
        if (
            not records[index].startswith("--- a/") or alias in seen or alias not in allowed
            or index + 1 >= len(records) or records[index + 1] != "+++ b/" + alias
            or len(seen) >= limits.files
        ):
            raise GenerationFailed(Failure.INVALID_PATCH)
        seen.add(alias)
        source = allowed[alias]
        path = source.file.path
        canonical.extend((f"--- a/{path}\t\n", f"+++ b/{path}\t\n"))
        index += 2
        cursor = previous_end = 0
        output: list[str] = []
        while index < len(records) and records[index].startswith("@@ "):
            start = index
            index, cursor, changed, old_position, new_position = _hunk(
                records, index, source, cursor, output,
            )
            changed_lines += changed
            if changed_lines > limits.changed_lines:
                raise GenerationFailed(Failure.INVALID_PATCH)
            hunk, previous_end = _render_hunk(
                records[start + 1:index], source, old_position, new_position, previous_end,
            )
            canonical.extend(hunk)
        output.extend(source.lines[cursor:])
        after = sha256((source.eol.join(output) + source.eol).encode("utf-8")).hexdigest()
        if not output or after == source.file.sha256:
            raise GenerationFailed(Failure.INVALID_PATCH)
        changes.append(ChangedFile(
            file_id=source.file.id, path=path, operation="MODIFY",
            before_sha256=source.file.sha256, after_sha256=after,
        ))
    rendered = "".join(canonical).encode("utf-8")
    if len(rendered) > limits.diff_bytes:
        raise GenerationFailed(Failure.INVALID_PATCH)
    return rendered, changes
