"""Admit only source-bound assertions and map them to existing CIR record types."""

from __future__ import annotations

from hashlib import sha256
from typing import TYPE_CHECKING

import rfc8785

from backend.analyzers.security.pipeline import INELIGIBLE
from backend.analyzers.security.snapshot import identifier, timestamp
from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import Artifact, Evidence, Finding, SourceLocation

from .context import Context, Unit
from .runtime import MODEL, OUTPUT_TOKENS, ReviewError

if TYPE_CHECKING:
    from .service import Candidate, Citation

DESCRIPTIONS = {
    "INPUT_VALIDATION": "Possible missing validation of untrusted data.",
    "SECRET_EXPOSURE": "Possible exposure of sensitive information.",
    "ACCESS_CONTROL": "Possible gap in an authorization check.",
    "CONFIGURATION": "Possible unsafe configuration.",
    "OTHER": "Possible security concern that requires manual classification.",
}
TOOL = {
    "tool_id": "llama.cpp", "version": "b12774 (171527522)", "version_reason": None,
    "config_sha256": None, "config_reason": "The API does not attest the launch configuration.",
}


def cite(context: Context, unit: Unit, citation: Citation) -> tuple[dict, set[str]]:
    first, last = citation.start_line, citation.end_line
    for excerpt in unit.excerpts:
        loc = excerpt.location
        if (citation.path != loc.path or citation.symbol_id != excerpt.symbol_id
                or not loc.start_line <= first <= last <= excerpt.last_line):
            continue
        text = "\n".join(excerpt.text.split("\n")[first - loc.start_line:last - loc.start_line + 1])
        if not citation.quote.strip() or citation.quote not in text:
            continue
        raw_lines = context.sources[loc.path].decode().replace("\r\n", "\n").split("\n")
        start_column = loc.start_column if first == loc.start_line else 1
        end_column = loc.end_column if last == loc.end_line else len(raw_lines[last - 1]) + 1
        if (first, start_column) >= (last, end_column):
            continue
        return ({"path": loc.path, "file_id": loc.file_id, "file_sha256": loc.file_sha256,
                 "symbol_id": excerpt.symbol_id, "start_line": first, "end_line": last,
                 "start_column": start_column, "end_column": end_column},
                set(context.evidence(excerpt, first, last)))
    raise ReviewError("FABRICATED_REFERENCE")


def admit_findings(context: Context, unit: Unit, proposals: list[Candidate]) -> dict:
    admitted = {}
    for proposal in proposals:
        loci, proofs = {}, set()
        for citation in proposal.locations:
            location, evidence = cite(context, unit, citation)
            coordinate_key = (location["file_id"], location["symbol_id"], location["start_line"],
                              location["start_column"], location["end_line"],
                              location["end_column"])
            loci[coordinate_key] = location
            proofs.update(evidence)
        proof_ids = sorted(set(proposal.evidence_ids))
        if not set(proof_ids) <= proofs:
            raise ReviewError("FABRICATED_EVIDENCE")
        scope = context.scope
        receipt = {
            "analysis_id": scope.analysis_id, "run_id": scope.run_id,
            "category": proposal.category, "description": DESCRIPTIONS[proposal.category],
            "locations": [loci[key] for key in sorted(loci)],
            "deterministic_evidence_ids": proof_ids,
        }
        digest = sha256(rfc8785.dumps(receipt)).hexdigest()
        # Quote text and order are excluded from the externally retained artifact and identity.
        base = {"schema_version": "1.0.0", "scope": scope,
                "subject_sha256": scope.baseline_sha256, "recorded_at": timestamp()}
        locations = [SourceLocation(
            **base, kind="SourceLocation", id=identifier("location", digest, str(number)),
            resolution="RESOLVED", reason=None, **value,
        ) for number, value in enumerate(receipt["locations"])]
        for location in locations:
            source_offsets(location, context.sources[location.path])
        artifact = Artifact(id=identifier("artifact", digest), sha256=digest,
                            media_type="application/json", redaction="MASKED")
        confidence = {"value": None, "reason": "The local review is an unconfirmed suggestion."}
        location_ids = [location.id for location in locations]
        evidence = Evidence(
            **base, kind="Evidence", id=identifier("evidence", digest), producer_kind="LLM",
            actor_id=None, tool=TOOL, rule_id=proposal.category, model={
                "provider": "local/llama.cpp", "model": MODEL, "revision": None,
                "revision_reason": "The model API reports an alias without a weight checksum.",
                "settings": {"temperature": 0, "seed": 0, "max_output_tokens": OUTPUT_TOKENS},
                "settings_reason": None,
            }, artifact_id=artifact.id, location_ids=location_ids,
            symbol_ids=sorted({location.symbol_id for location in locations}),
            verification="UNCONFIRMED", confidence=confidence, redaction="MASKED",
        )
        finding = Finding(
            **base, kind="Finding", id=identifier("finding", digest), rule_id=proposal.category,
            tool=TOOL, classification="SECURITY_REVIEW", category="SECURITY", status="UNVERIFIED",
            location_ids=location_ids, evidence_ids=[evidence.id, *proof_ids],
            confidence=confidence,
            eligibility="INELIGIBLE", eligibility_reason=INELIGIBLE,
        )
        admitted[digest] = (artifact, [*locations, evidence, finding], receipt)
    return admitted
