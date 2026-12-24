"""Normalize deterministic scanner reports into a closed CIR graph."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import rfc8785

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import ContractBundle, Scope, SourceLocation, ToolProvenance
from backend.core.schemas.validation import ContractViolation, validate_bundle

from .scanners import TOOLS, Observation, Receipt, scan_tool
from .snapshot import InvalidSnapshot, identifier, snapshot_scope, timestamp, verify_sources

MASK = "[REDACTED]"
INELIGIBLE = "Security findings require manual review and cannot start quality refactoring."
LOCATION_UNKNOWN = "Scanner coordinates could not be bound to a source range."
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Scan:
    bundle: ContractBundle
    public: dict


def _position(raw: bytes, offset: int) -> tuple[int, int]:
    if not 0 <= offset <= len(raw):
        raise ValueError
    if raw[offset:offset + 1] == b"\r" and raw[offset:offset + 2] != b"\r\n":
        raise ValueError
    prefix = raw[:offset].decode("utf-8")
    tail = prefix.rsplit("\n", 1)[-1]
    if tail.endswith("\r"):
        if raw[offset:offset + 1] != b"\n":
            raise ValueError
        tail = tail[:-1]
    return prefix.count("\n") + 1, len(tail) + 1


def _location(base: dict, file: dict, observation: Observation, raw: bytes, key: str) -> dict:
    entry = {
        **base, "kind": "SourceLocation", "id": identifier("location", key),
        "path": file["path"], "file_id": file["id"], "file_sha256": file["sha256"],
        "symbol_id": None,
    }
    if observation.offsets is not None:
        try:
            start, end = observation.offsets
            sl, sc = _position(raw, start)
            el, ec = _position(raw, end)
            resolved = {
                **entry, "resolution": "RESOLVED", "reason": None,
                "start_line": sl, "start_column": sc, "end_line": el, "end_column": ec,
            }
            source_offsets(SourceLocation.model_validate(resolved), raw)
            return resolved
        except (ValueError, ContractViolation):
            pass
    return {
        **entry, "resolution": "UNRESOLVED", "reason": LOCATION_UNKNOWN,
        "start_line": None, "start_column": None, "end_line": None, "end_column": None,
    }


def _summarize(receipt: Receipt, sources: dict[str, bytes]) -> dict:
    tool = ToolProvenance(
        tool_id=receipt.tool,
        version=receipt.version,
        version_reason=None if receipt.version else "No scanner version was verified.",
        config_sha256=receipt.config_sha256,
        config_reason=None if receipt.config_sha256 else "No rules or advisory data were verified.",
    ).model_dump(mode="json")
    scope_digest = sha256(rfc8785.dumps([
        [name, sha256(sources[name]).hexdigest()] for name in receipt.included
    ])).hexdigest()
    sources_by_tool = {
        "gitleaks": "Embedded default rules plus the pinned Genesis rule file.",
        "semgrep": "Pinned Genesis local Python and JavaScript/TypeScript rules.",
        "osv-scanner": "Operator-provided OSV offline advisory archives.",
    }
    return {
        "tool": tool, "rules": sources_by_tool[receipt.tool], "status": receipt.status,
        "reason": receipt.reason, "in_scope_files": len(receipt.included),
        "out_of_scope_files": receipt.excluded, "scope_sha256": scope_digest,
        "findings": len(receipt.observations),
    }


def normalize(
    description: dict, sources: dict[str, bytes], receipts: list[Receipt], *,
    approved_scope: Scope | None = None,
) -> Scan:
    identity = snapshot_scope(description, sources)
    if approved_scope is not None:
        identity = identity.model_copy(update={
            "analysis_id": approved_scope.analysis_id, "run_id": approved_scope.run_id,
        })
        if identity != approved_scope:
            raise InvalidSnapshot("Analysis and scanner snapshot identities differ.")
    scope = identity.model_dump(mode="json")
    baseline = scope["baseline_sha256"]
    base = {
        "schema_version": "1.0.0", "scope": scope, "subject_sha256": baseline,
        "recorded_at": timestamp(),
    }
    artifacts, records, findings, summaries = [], [], [], []
    files = {
        path: {
            "id": identifier("file", baseline, path),
            "path": path, "sha256": sha256(raw).hexdigest(), "subject_sha256": baseline,
            "is_symlink": False, "frozen": False, "protected_test": False,
        }
        for path, raw in sources.items()
    }
    confidence = {"value": None, "reason": "Scanner output is not a calibrated probability."}
    for receipt in receipts:
        summary = _summarize(receipt, sources)
        tool = summary["tool"]
        observations = receipt.observations or (None,)
        for observation in observations:
            rule = observation.rule if observation else None
            key = identifier(
                "scan", scope["run_id"], baseline, receipt.tool, tool["config_sha256"] or "",
                summary["scope_sha256"], rule or "",
                observation.path if observation else "",
                str(observation.offsets) if observation else "",
            )
            location = _location(
                base, files[observation.path], observation, sources[observation.path], key,
            ) if observation else None
            redaction = "MASKED" if observation else "NO_SENSITIVE_CONTENT"
            safe_receipt = {
                "scope": scope, "tool": tool, "rule_id": rule, "status": receipt.status,
                "scope_sha256": summary["scope_sha256"], "excerpt": MASK if observation else None,
            }
            digest = sha256(rfc8785.dumps(safe_receipt)).hexdigest()
            artifact_id = identifier("artifact", key, digest)
            evidence_id = identifier("evidence", key)
            artifacts.append({
                "id": artifact_id, "sha256": digest, "media_type": "application/json",
                "redaction": redaction,
            })
            records.append({
                **base, "kind": "Evidence", "id": evidence_id, "rule_id": rule, "tool": tool,
                "producer_kind": "DETERMINISTIC_TOOL", "actor_id": None, "model": None,
                "artifact_id": artifact_id, "location_ids": [location["id"]] if location else [],
                "symbol_ids": [], "confidence": confidence, "redaction": redaction,
                "verification": "VERIFIED" if receipt.status == "COMPLETED" else "UNAVAILABLE",
            })
            if location:
                records.append(location)
                finding_id = identifier("finding", key)
                records.append({
                    **base, "kind": "Finding", "id": finding_id, "rule_id": rule, "tool": tool,
                    "classification": "SECURITY_REVIEW", "category": "SECURITY", "status": "OPEN",
                    "location_ids": [location["id"]], "evidence_ids": [evidence_id],
                    "confidence": confidence, "eligibility": "INELIGIBLE",
                    "eligibility_reason": INELIGIBLE,
                })
                findings.append({
                    "id": finding_id, "rule_id": rule, "tool": receipt.tool,
                    "classification": "SECURITY_REVIEW", "eligibility": "INELIGIBLE",
                    "eligibility_reason": INELIGIBLE, "excerpt": MASK,
                    "source_line": location["start_line"],
                    "location_status": location["resolution"],
                    "evidence_id": evidence_id, "artifact_id": artifact_id,
                    "artifact_sha256": digest, "receipt": safe_receipt,
                })
        summaries.append(summary)

    bundle = validate_bundle({
        "schema_version": "1.0.0", "mode": "INTERCHANGE", "scope": scope,
        "files": list(files.values()), "artifacts": artifacts, "test_suites": [],
        "attempts": [], "records": records,
    })
    omitted = len(description["manifest"].get("excluded", []))
    incomplete = omitted or any(r.status != "COMPLETED" for r in receipts)
    status = "INCOMPLETE" if incomplete else ("FINDINGS" if findings else "CLEAN")
    return Scan(bundle, {
        "scope": scope, "status": status, "intake_exclusions": omitted,
        "scanners": summaries, "findings": findings,
    })


def scan_version(snapshots, actor: str, version_id: str) -> Scan:
    info = snapshots.describe(actor, version_id)
    configured = os.environ.get("GENESIS_OSV_CACHE")
    advisory_cache = Path(configured) if configured else None
    with snapshots.workspace(actor, version_id, "candidate") as derivative:
        if derivative.baseline_sha256 != info["manifest_sha256"]:
            raise InvalidSnapshot("Source snapshot identity did not match.")
        sources = verify_sources(derivative.path, info["manifest"], derivative.baseline_sha256)
        with TemporaryDirectory(prefix="genesis-security-") as location:
            root = Path(location).resolve()
            receipts = [scan_tool(tool, root, sources, advisory_cache) for tool in TOOLS]
        result = normalize(info, sources, receipts)
    public = result.public
    LOGGER.info(
        "security_scan status=%s findings=%d sample=%s",
        public["status"], len(public["findings"]), MASK if public["findings"] else "none",
    )
    return result
