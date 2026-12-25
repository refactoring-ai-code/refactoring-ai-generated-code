"""Assemble and validate an internal CIR context and its masked budget input."""

from dataclasses import dataclass, field
from hashlib import sha256
from uuid import uuid4

import rfc8785

from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import (
    ContextExclusion,
    ContextPackage,
    ContractBundle,
    DependencyEdge,
    Evidence,
    FileIdentity,
    Finding,
    SourceLocation,
)
from backend.core.schemas.validation import PatchPolicy, check, path_matches, validate_bundle
from backend.core.workflow import utc_now

from .budget import TokenMeasure, measure_budget
from .gate1 import ApprovedSelection
from .graph import DependencyGraph, SymbolIndex


@dataclass(frozen=True)
class ContextResult:
    package: ContextPackage = field(repr=False)
    # The catalog resolves CIR references for trusted code; do not publish or log it.
    catalog: ContractBundle = field(repr=False)
    read_files: tuple[FileIdentity, ...] = field(repr=False)
    write_files: tuple[FileIdentity, ...] = field(repr=False)
    masked_payload: bytes | None = field(repr=False)


def _files(bundle: ContractBundle) -> dict[str, tuple[str, str, str]]:
    return {file.id: (file.path, file.sha256, file.subject_sha256) for file in bundle.files}


def _with_symbols(
    baseline: ContractBundle, java: ContractBundle | None, policy: PatchPolicy
) -> ContractBundle:
    if java is None:
        return baseline
    java = validate_bundle(java)
    check(
        java.scope == baseline.scope
        and java.mode == "INTERCHANGE"
        and _files(java) == _files(baseline)
        and all(record.subject_sha256 == baseline.scope.baseline_sha256 for record in java.records),
        "SCOPE_MISMATCH",
        "symbol_evidence",
    )
    records = {record.id: record for record in baseline.records}
    artifacts = {artifact.id: artifact for artifact in baseline.artifacts}
    for artifact in java.artifacts:
        check(artifacts.get(artifact.id, artifact) == artifact, field="artifacts")
        artifacts[artifact.id] = artifact
    for record in java.records:
        check(records.get(record.id, record) == record, field="symbol_evidence")
        records[record.id] = record
    return validate_bundle(
        baseline.model_copy(
            update={"records": list(records.values()), "artifacts": list(artifacts.values())}
        ),
        patch_policy=policy,
    )


def _writable(file: FileIdentity, policy: PatchPolicy) -> bool:
    return not (
        file.is_symlink or file.frozen or file.protected_test
        or path_matches(file.path, policy.protected_paths)
    )


def _verified(evidence: Evidence) -> bool:
    return evidence.verification == "VERIFIED" and evidence.producer_kind != "LLM"


def _opaque(identifier: str | None) -> str | None:
    return None if identifier is None else sha256(identifier.encode("utf-8")).hexdigest()


def _masked_payload(
    *,
    roles: dict[str, list[str]],
    edges: list[DependencyEdge],
    unresolved: set[str],
    baseline: ContractBundle,
) -> bytes:
    # Export only fixed vocabulary, digests and opaque links. Even paths and signatures
    # can contain sensitive data. They stay in the trusted catalog alongside raw evidence.
    return rfc8785.dumps({
        "scope": {
            "project": _opaque(baseline.scope.project_id),
            "version": _opaque(baseline.scope.version_id),
            "baseline_sha256": baseline.scope.baseline_sha256,
            "source_revision": baseline.scope.source_revision,
            "analysis": _opaque(baseline.scope.analysis_id),
            "run": _opaque(baseline.scope.run_id),
        },
        "references": {
            role: [_opaque(value) for value in ids] for role, ids in roles.items()
        },
        "dependencies": [
            {
                "id": _opaque(edge.id),
                "from": _opaque(edge.from_symbol_id),
                "to": _opaque(edge.to_symbol_id),
                "relationship": edge.relationship,
                "resolution": "UNRESOLVED" if edge.id in unresolved else "RESOLVED",
            }
            for edge in edges
        ],
    })


def assemble_context(
    approval: ApprovedSelection,
    java: ContractBundle | None,
    *,
    finding_id: str,
    max_tokens: int,
    measure_tokens: TokenMeasure | None = None,
    effect_evidence_id: str | None = None,
    focus: str | None = None,
) -> ContextResult:
    """Assemble context from trusted inputs; an effects claim requires separate review evidence."""
    base, selection = approval.bundle, approval.selection
    policy = PatchPolicy(base.scope, (), tuple(base.files), tuple(base.test_suites))
    check(finding_id in selection.selected_finding_ids, "FORBIDDEN_SCOPE", "target_finding_id")
    bundle = _with_symbols(base, java, policy)
    records = {record.id: record for record in bundle.records}
    check(records.get(selection.id) == selection, "STALE_SELECTION", "selection_id")
    finding = records[finding_id]
    assert isinstance(finding, Finding)
    index = SymbolIndex(bundle)
    graph = DependencyGraph(bundle, index)
    file_catalog = {file.id: file for file in bundle.files}

    locations = [index.locations[identifier] for identifier in finding.location_ids]
    affected_files = {file_catalog[location.file_id].id for location in locations}
    check(
        all(_writable(file_catalog[identifier], policy) for identifier in affected_files),
        "FORBIDDEN_SCOPE",
        "write_files",
    )
    approved_locations = {}
    missing = set()
    for location in locations:
        source = approval.sources[location.path]
        match = index.enclosing(location, source)
        if match is None:
            missing.add(location.id)
        else:
            approved_locations[location.id] = match.id
    selected_symbols = set(approved_locations.values())
    target_id = next(iter(selected_symbols)) if len(selected_symbols) == 1 and not missing else None
    if focus is not None and not missing and focus in selected_symbols:
        target_id = focus
    if target_id is None:
        missing.add(finding.id)

    edges_by_id = {
        edge.id: edge for symbol in selected_symbols for edge in graph.incident.get(symbol, ())
    }
    edges = [edges_by_id[identifier] for identifier in sorted(edges_by_id)]
    unresolved = {edge.id for edge in edges if not graph.resolved(edge)}
    callers = set()
    callees = set()
    involved = set(selected_symbols)
    for edge in edges:
        involved.add(edge.from_symbol_id)
        if edge.to_symbol_id is not None:
            involved.add(edge.to_symbol_id)
        if edge.relationship == "CALL" and edge.id not in unresolved and target_id is not None:
            if edge.to_symbol_id == target_id:
                callers.add(edge.from_symbol_id)
            if edge.from_symbol_id == target_id:
                callees.add(edge.to_symbol_id)
    symbols = [index.symbols[identifier] for identifier in sorted(involved)]
    public = sorted(symbol.id for symbol in symbols if symbol.public_api is True)
    missing.update(
        symbol.id
        for symbol in symbols
        if symbol.resolution == "RESOLVED"
        and (symbol.signature is None or symbol.public_api is None)
    )
    evidence = {identifier for symbol in symbols for identifier in symbol.evidence_ids}
    evidence.update(identifier for edge in edges for identifier in edge.evidence_ids)
    evidence.update(finding.evidence_ids)
    for identifier in selection.baseline_test_result_ids:
        evidence.update(records[identifier].evidence_ids)

    # F04 only supplies CALL observations. A trusted caller can cite separate
    # independent review for the effects of this exact target; absence is unknown.
    effect_proof = records.get(effect_evidence_id)
    effects_reviewed = (
        isinstance(effect_proof, Evidence)
        and _verified(effect_proof)
        and effect_proof.redaction in {"MASKED", "NO_SENSITIVE_CONTENT"}
        and effect_proof.subject_sha256 == base.scope.baseline_sha256
        and target_id in effect_proof.symbol_ids
        and not unresolved
    )
    effects = [
        f"{edge.relationship} {edge.to_symbol_id}"
        for edge in edges
        if edge.from_symbol_id == target_id
        and edge.relationship in {"READ", "WRITE"}
        and edge.id not in unresolved
    ]
    if effects_reviewed:
        evidence.add(effect_proof.id)
    evidence_records = [records[identifier] for identifier in sorted(evidence)]
    independent = {
        record.id
        for record in evidence_records
        if _verified(record) and record.subject_sha256 == base.scope.baseline_sha256
    }
    for reference in [*symbols, *edges]:
        if not independent.intersection(reference.evidence_ids):
            missing.add(reference.id)
    if not independent:
        missing.add(finding.id)

    location_ids = (
        set(finding.location_ids)
        | {symbol.location_id for symbol in symbols}
        | {identifier for record in evidence_records for identifier in record.location_ids}
    )
    read_files = set(affected_files)
    for identifier in location_ids:
        location = index.locations[identifier]
        if location.resolution != "RESOLVED":
            continue
        file = file_catalog[location.file_id]
        check(not file.is_symlink, "FORBIDDEN_SCOPE", "read_files")
        source_offsets(location, approval.sources[file.path])
        read_files.add(file.id)

    roles = {
        "selection": [selection.id],
        "finding": [finding.id],
        "target": [target_id] if target_id is not None else [],
        "locations": sorted(location_ids),
        "callers": sorted(callers),
        "callees": sorted(callees),
        "symbols": sorted(involved),
        "edges": sorted(edges_by_id),
        "public_signatures": public,
        "baseline_tests": sorted(selection.baseline_test_result_ids),
        "evidence": sorted(evidence),
        "model_evidence": [record.id for record in evidence_records if record.model is not None],
        "read_files": sorted(read_files),
        "write_files": sorted(affected_files),
    }
    payload = _masked_payload(roles=roles, edges=edges, unresolved=unresolved, baseline=base)
    budget = measure_budget(payload, max_tokens, measure_tokens)
    reasons = []
    if missing:
        reasons.append("Critical symbol metadata, links or independent evidence are missing.")
    if unresolved:
        reasons.append("External, dynamic or otherwise unresolved dependencies require context.")
    if not effects_reviewed:
        reasons.append("The critical side effects are not independently reviewed.")
    if budget.measurement == "UNKNOWN":
        reasons.append(budget.reason)
    elif budget.used_tokens > budget.max_tokens:
        reasons.append("The complete masked context exceeds the measured token budget.")

    package = ContextPackage(
        schema_version="1.0.0",
        kind="ContextPackage",
        id=f"context:{uuid4().hex}",
        scope=base.scope,
        subject_sha256=base.scope.baseline_sha256,
        recorded_at=utc_now(),
        selection_id=selection.id,
        target_finding_id=finding.id,
        target_symbol_id=target_id,
        source_location_ids=roles["locations"],
        caller_symbol_ids=roles["callers"],
        callee_symbol_ids=roles["callees"],
        dependency_ids=roles["edges"],
        test_result_ids=roles["baseline_tests"],
        public_api_symbol_ids=public,
        known_side_effects=effects,
        side_effect_status="KNOWN" if effects_reviewed else "UNKNOWN",
        budget=budget,
        included_ids=sorted({identifier for group in roles.values() for identifier in group}),
        excluded=[
            ContextExclusion(
                reference_id=identifier, reason="Artifact content stays in trusted storage."
            )
            for identifier in sorted({record.artifact_id for record in evidence_records})
        ],
        missing_critical_ids=sorted(missing),
        unresolved_dependency_ids=sorted(unresolved),
        artifact_ids=[],
        redaction="MASKED",
        evidence_ids=roles["evidence"],
        completeness="INCOMPLETE" if reasons else "COMPLETE",
        reasons=reasons,
    )
    # Add the derived symbol links in this catalog only. The approved Finding and
    # saved selection/fingerprints are deliberately reused byte-for-byte.
    enriched = [
        record.model_copy(update={"symbol_id": approved_locations[record.id]})
        if isinstance(record, SourceLocation) and record.id in approved_locations
        else record
        for record in bundle.records
    ]
    catalog = validate_bundle(
        bundle.model_copy(update={"records": [*enriched, package]}),
        patch_policy=policy,
    )
    return ContextResult(
        package,
        catalog,
        tuple(file_catalog[identifier] for identifier in roles["read_files"]),
        tuple(file_catalog[identifier] for identifier in roles["write_files"]),
        None if reasons else payload,
    )
