"""Combine verified F10 edits in original line coordinates."""

import re
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import groupby
from pathlib import Path

from backend.core.schemas.validation import PatchPolicy
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits
from backend.storage.input_validation import MAX_FILE_BYTES, MAX_TOTAL_BYTES
from backend.validation.candidates.workspace import InvalidCandidate, verify_candidate

_HUNK = re.compile(rb"@@ -([0-9]+),([0-9]+) \+[0-9]+,([0-9]+) @@")


class PatchCollision(ValueError):
    """Two selected patches modify the same original span or insertion point."""


@dataclass(frozen=True)
class Edit:
    start: int
    end: int
    lines: tuple[bytes, ...]


def _edits(diff: bytes) -> dict[str, list[Edit]]:
    # Input has already passed the F10 parser and been compared byte-for-byte
    # with its canonical rendering, including the original file's line endings.
    by_path = {}
    lines = iter(diff.removesuffix(b"\n").split(b"\n"))
    for line in lines:
        if line.startswith(b"--- a/"):
            edits = by_path.setdefault(line[6:-1].decode(), [])
            next(lines)  # Canonical new-file header.
            continue
        match = _HUNK.fullmatch(line)
        if match is None:
            raise InvalidCandidate("PATCH_DIFF_INVALID")
        cursor, old_count, new_count = map(int, match.groups())
        cursor -= 1
        body = []
        while old_count or new_count:
            row = next(lines)
            body.append(row)
            old_count -= not row.startswith(b"+")
            new_count -= not row.startswith(b"-")
        for context, rows in groupby(body, lambda row: row.startswith(b" ")):
            if context:
                cursor += sum(1 for _ in rows)
                continue
            start = cursor
            added = []
            for row in rows:
                if row.startswith(b"-"):
                    cursor += 1
                else:
                    added.append(row[1:])
            edits.append(Edit(start, cursor, tuple(added)))
    return by_path


def _render(original: bytes, edits: list[Edit]) -> bytes:
    lines = original.split(b"\n")
    result = []
    cursor = 0
    previous = None
    for edit in sorted(edits, key=lambda item: (item.start, item.end)):
        if edit.start < cursor or (
            previous is not None and edit.start == previous.start
            and (edit.start == edit.end or previous.start == previous.end)
        ):
            raise PatchCollision()
        result.extend(lines[cursor:edit.start])
        result.extend(edit.lines)
        cursor = edit.end
        previous = edit
    result.extend(lines[cursor:])
    return b"\n".join(result)


def combine(
    root: Path, before: dict[str, bytes], drafts: tuple[PatchDraft, ...], baseline: PatchPolicy,
) -> dict[str, bytes]:
    edits = defaultdict(list)
    for draft in drafts:
        policy = PatchPolicy(
            baseline.expected_scope, tuple(draft.candidate.allowed_paths), baseline.expected_files,
            baseline.expected_test_suites, baseline.protected_paths,
        )
        changes = verify_candidate(before, draft, policy, Limits())
        parsed = _edits(draft.diff)
        for change in changes:
            path = change.path
            if sha256(_render(before[path], parsed[path])).hexdigest() != change.after_sha256:
                raise InvalidCandidate("PATCH_OUTPUT_HASH_INVALID")
            edits[path].extend(parsed[path])

    outputs = dict(before)
    for path, changes in sorted(edits.items()):
        outputs[path] = _render(before[path], changes)
        if len(outputs[path]) > MAX_FILE_BYTES:
            raise InvalidCandidate("COMBINATION_FILE_TOO_LARGE")
    if sum(map(len, outputs.values())) > MAX_TOTAL_BYTES:
        raise InvalidCandidate("COMBINATION_TOO_LARGE")
    for path in sorted(edits):
        (root / path).write_bytes(outputs[path])
    return outputs
