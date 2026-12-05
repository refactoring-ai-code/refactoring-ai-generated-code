"""Translate the structured Groq response into the standard provider proposal."""

import json
from collections import defaultdict
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

_LINE_SCHEMA = {"type": "array", "items": {"type": "string"}}


def _object_schema(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_EDIT_SCHEMA = _object_schema({
    "file_alias": {"type": "string"},
    "start_line": {"type": "integer"},
    "original_lines": _LINE_SCHEMA,
    "replacement_lines": _LINE_SCHEMA,
})
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "bounded_patch_hunks",
        "strict": True,
        "schema": _object_schema({
            "first_edit": _EDIT_SCHEMA,
            "more_edits": {"type": "array", "items": _EDIT_SCHEMA},
            "explanation": {"type": "string"},
        }),
    },
}


class _Edit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    file_alias: Annotated[str, Field(pattern=r"^source-[0-9]{1,2}\.[a-z]+$", max_length=24)]
    start_line: Annotated[int, Field(ge=1, le=999_999)]
    original_lines: Annotated[list[str], Field(max_length=200)]
    replacement_lines: Annotated[list[str], Field(max_length=200)]


class _Patch(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    first_edit: _Edit
    more_edits: Annotated[list[_Edit], Field(max_length=199)]
    explanation: Annotated[str, Field(min_length=1, max_length=2048)]


def to_proposal(content: str) -> str:
    patch = _Patch.model_validate_json(content)
    edits_by_file: dict[str, list[_Edit]] = defaultdict(list)
    for edit in (patch.first_edit, *patch.more_edits):
        edits_by_file[edit.file_alias].append(edit)

    output = []
    for alias, edits in edits_by_file.items():
        output.extend((f"--- a/{alias}", f"+++ b/{alias}"))
        line_delta = 0
        previous_end = 0
        for edit in edits:
            removed = edit.original_lines
            added = edit.replacement_lines
            if removed == added or any(
                "\n" in line or "\r" in line or "\x00" in line for line in (*removed, *added)
            ):
                raise ValueError("Invalid Groq hunk lines.")
            old_offset = edit.start_line - 1
            if old_offset < previous_end:
                raise ValueError("Groq hunks must be sorted and non-overlapping.")
            new_offset = old_offset + line_delta
            old_line = old_offset + bool(removed)
            new_line = new_offset + bool(added)
            output.append(f"@@ -{old_line},{len(removed)} +{new_line},{len(added)} @@")
            output.extend("-" + line for line in removed)
            output.extend("+" + line for line in added)
            previous_end = old_offset + len(removed)
            line_delta += len(added) - len(removed)
    return json.dumps({"diff": "\n".join(output) + "\n", "explanation": patch.explanation})
