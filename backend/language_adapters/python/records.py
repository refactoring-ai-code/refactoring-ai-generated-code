"""CIR records shared by the Python tool integrations."""

from dataclasses import dataclass, field
from hashlib import sha256

import rfc8785

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import SourceLocation
from backend.core.schemas.validation import ContractViolation, canonical_sha256

DETERMINISTIC = {"value": 1.0, "reason": None}


def provenance(name: str, version: str | None, config: dict) -> dict:
    return {
        "tool_id": name,
        "version": version,
        "version_reason": None if version else "tool version did not run or could not be verified",
        "config_sha256": canonical_sha256(config),
        "config_reason": None,
    }


def proof(tool: dict, evidence_id: str, *tools: tuple[str, str]) -> tuple:
    return tool, [
        {"name": name, "version": version, "status": "AVAILABLE", "reason": None}
        for name, version in tools
    ], [evidence_id]


@dataclass
class Records:
    base: dict
    identify: callable
    component_id: str
    files: dict
    sources: dict
    entries: list[dict] = field(default_factory=list)
    artifacts: list[dict] = field(default_factory=list)

    def id(self, kind: str, *parts) -> str:
        return self.identify(kind, "python", self.base["subject_sha256"], self.component_id, *parts)

    def add(self, kind: str, identifier: str, **fields) -> dict:
        record = {**self.base, "kind": kind, "id": identifier, **fields}
        self.entries.append(record)
        return record

    def location(self, path: str, span: tuple | None, key: tuple, symbol_id=None) -> dict:
        file = self.files[path]
        record = dict(
            path=path, file_id=file["id"], file_sha256=file["sha256"], symbol_id=symbol_id,
            resolution="RESOLVED", reason=None,
            start_line=None, start_column=None, end_line=None, end_column=None,
        )
        identifier = self.id("location", *key)
        if span is not None:
            record.update(zip(("start_line", "start_column", "end_line", "end_column"), span,
                              strict=True))
            try:
                source_offsets(SourceLocation.model_validate({
                    **self.base, "kind": "SourceLocation", "id": identifier, **record,
                }), self.sources[path])
            except (ContractViolation, ValueError):
                span = None
        if span is None:
            record.update(
                resolution="UNRESOLVED", reason="tool position has no verified UTF-8 source range",
                start_line=None, start_column=None, end_line=None, end_column=None,
            )
        return self.add("SourceLocation", identifier, **record)

    def evidence(
        self, label: str, tool: dict, payload: dict | list | bytes, *, locations=(), symbols=(),
    ) -> str:
        content = payload if isinstance(payload, bytes) else rfc8785.dumps(payload)
        digest = sha256(content).hexdigest()
        artifact_id = self.id("artifact", label, digest)
        self.artifacts.append({
            "id": artifact_id, "sha256": digest, "media_type": "application/json",
            "redaction": "UNREVIEWED",
        })
        evidence_id = self.id("evidence", label)
        self.add(
            "Evidence", evidence_id, producer_kind="DETERMINISTIC_TOOL", actor_id=None,
            tool=tool, rule_id=None, model=None, artifact_id=artifact_id,
            location_ids=list(locations), symbol_ids=list(symbols),
            verification="VERIFIED", confidence=DETERMINISTIC, redaction="UNREVIEWED",
        )
        return evidence_id
