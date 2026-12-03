"""Contract-based F09 tests with byte-bound sources and an injected token counter."""

from dataclasses import replace
from hashlib import sha256

import pytest
from conftest import manifest_for, manifest_sha256, scope_for

from backend.analyzers.security.snapshot import git_tree_id
from backend.core.schemas.models import (
    ContractBundle,
    DependencyEdge,
    Evidence,
    FileIdentity,
    Finding,
    IssueSelection,
    SourceLocation,
    Symbol,
)
from backend.core.schemas.validation import (
    ContractViolation,
    finding_fingerprint,
    selection_fingerprint,
    validate_bundle,
)
from backend.language_adapters.analysis import analyze_snapshot
from backend.refactoring.context.builder import assemble_context
from backend.refactoring.context.gate1 import ApprovedSelection

STAMP = "2026-12-03T00:00:00Z"
PRIVATE_MARKER = "internal-operator-material-example"
TOOL = {
    "tool_id": "contract-fixture",
    "version": "1",
    "version_reason": None,
    "config_sha256": None,
    "config_reason": "Synthetic contract example.",
}
SOURCE_FILES = {
    "Main.java": (
        b"class Main {\n"
        b"  int work(int n) { return n; }\n"
        b"  int work(String s) { return s.length(); }\n"
        b"}\n"
    ),
    "Helper.java": (
        b'class Helper {\n  int invoke() { return new Main().work("x"); }\n}\n'
    ),
    "tests/Locked.java": b"class Locked {}\n",
}


@pytest.fixture
def inputs():
    sources = dict(SOURCE_FILES)
    digest = manifest_sha256(manifest_for(sources))
    scope = scope_for(digest).model_copy(update={"source_revision": git_tree_id(sources)})
    base = {
        "schema_version": "1.0.0",
        "scope": scope,
        "subject_sha256": digest,
        "recorded_at": STAMP,
    }
    files = [
        FileIdentity(
            id=f"file:{path.split('/')[-1]}",
            path=path,
            sha256=sha256(data).hexdigest(),
            subject_sha256=digest,
            is_symlink=False,
            frozen=path.startswith("tests/"),
            protected_test=path.startswith("tests/"),
        )
        for path, data in sources.items()
    ]

    def location(label, file, line, start, end):
        return SourceLocation(
            **base,
            kind="SourceLocation",
            id=f"location:{label}",
            path=file.path,
            file_id=file.id,
            file_sha256=file.sha256,
            resolution="RESOLVED",
            reason=None,
            start_line=line,
            start_column=start,
            end_line=line,
            end_column=end,
            symbol_id=None,
        )

    def proof(label, *, location_ids=(), symbol_ids=(), redaction="UNREVIEWED"):
        artifact = {
            "id": f"artifact:{label}",
            "sha256": sha256(label.encode()).hexdigest(),
            "media_type": "application/json",
            "redaction": redaction,
        }
        record = Evidence(
            **base,
            kind="Evidence",
            id=f"evidence:{label}",
            producer_kind="DETERMINISTIC_TOOL",
            actor_id=None,
            tool=TOOL,
            rule_id=PRIVATE_MARKER,
            model=None,
            artifact_id=artifact["id"],
            location_ids=list(location_ids),
            symbol_ids=list(symbol_ids),
            verification="VERIFIED",
            confidence={"value": 1.0, "reason": None},
            redaction=redaction,
        )
        return record, artifact

    selected = location("selected", files[0], 3, 31, 40)
    quality, raw_quality = proof("quality", location_ids=[selected.id])
    finding = Finding(
        **base,
        kind="Finding",
        id="finding:approved",
        classification="QUALITY_REFACTOR",
        category="QUALITY",
        rule_id=PRIVATE_MARKER,
        tool=TOOL,
        location_ids=[selected.id],
        evidence_ids=[quality.id],
        confidence={"value": 1.0, "reason": None},
        eligibility="ELIGIBLE",
        eligibility_reason=None,
        status="OPEN",
    )
    suite = {"id": "suite:frozen", "sha256": "1" * 64, "case_ids": ["case:locked"]}
    test = {
        **base,
        "kind": "TestResult",
        "id": "test:frozen",
        "suite_id": suite["id"],
        "suite_sha256": suite["sha256"],
        "tool": TOOL,
        "environment_sha256": "2" * 64,
        "execution_status": "COMPLETED",
        "outcome": "PASSED",
        "total": 1,
        "passed": 1,
        "failed": 0,
        "skipped": 0,
        "reason": None,
        "evidence_ids": [quality.id],
    }
    snapshots = [{"finding_id": finding.id, "fingerprint": finding_fingerprint(finding)}]
    selection = IssueSelection(
        **base,
        kind="IssueSelection",
        id="selection:approved",
        actor_id="actor:owner",
        approval_ref="approval:stored",
        created_at=STAMP,
        selected_finding_ids=[finding.id],
        baseline_test_result_ids=[test["id"]],
        snapshots=snapshots,
        fingerprint=selection_fingerprint(scope, snapshots),
        eligibility="ELIGIBLE",
        reasons=[],
    )
    common = {
        "schema_version": "1.0.0",
        "mode": "INTERCHANGE",
        "scope": scope,
        "files": files,
        "attempts": [],
    }
    gate = ContractBundle.model_validate({
        **common,
        "records": [selected, quality, finding, test, selection],
        "artifacts": [raw_quality],
        "test_suites": [suite],
    })
    observed, raw_java = proof("java")
    effects, reviewed = proof(
        "effects", symbol_ids=["symbol:work-string"], redaction="MASKED"
    )
    declarations = [
        ("work-int", location("work-int", files[0], 2, 3, 32), "work(int)"),
        ("work-string", location("work-string", files[0], 3, 3, 44), "work(String)"),
        ("invoke", location("invoke", files[1], 2, 3, 29), PRIVATE_MARKER),
    ]
    java_records = [observed, effects]
    for label, declaration, signature in declarations:
        java_records.extend([
            declaration,
            Symbol(
                **base,
                kind="Symbol",
                id=f"symbol:{label}",
                language="JAVA",
                name=label,
                signature=signature,
                location_id=declaration.id,
                resolution="RESOLVED",
                reason=None,
                public_api=True,
                evidence_ids=[observed.id],
            ),
        ])
    java_records.append(DependencyEdge(
        **base,
        kind="DependencyEdge",
        id="dependency:caller",
        from_symbol_id="symbol:invoke",
        to_symbol_id="symbol:work-string",
        relationship="CALL",
        resolution="RESOLVED",
        reason=None,
        evidence_ids=[observed.id],
    ))
    java = validate_bundle({
        **common,
        "records": java_records,
        "artifacts": [raw_java, reviewed],
        "test_suites": [],
    })
    return ApprovedSelection(gate, selection, sources), java


def build(inputs, **overrides):
    approval, java = inputs
    options = {
        "finding_id": "finding:approved",
        "max_tokens": 100,
        "measure_tokens": lambda _: 100,
        "effect_evidence_id": "evidence:effects",
    }
    return assemble_context(approval, java, **(options | overrides))


def test_exact_overload_bound_scope_and_masked_reference_payload(inputs):
    approval, _ = inputs
    measured = []

    def counter(payload):
        measured.append(payload)
        return 100

    result = build(inputs, measure_tokens=counter)
    package = result.package
    assert package.completeness == "COMPLETE"
    assert package.target_symbol_id == "symbol:work-string"
    assert package.caller_symbol_ids == ["symbol:invoke"]
    assert package.test_result_ids == approval.selection.baseline_test_result_ids
    assert package.scope == approval.bundle.scope
    assert package.subject_sha256 == package.scope.baseline_sha256
    assert [file.path for file in result.write_files] == ["Main.java"]
    assert {file.path for file in result.read_files} == {"Main.java", "Helper.java"}
    assert result.write_files[0].sha256 == sha256(approval.sources["Main.java"]).hexdigest()
    assert result.masked_payload == measured[0]
    for private in (b"Main.java", b"work(String)", PRIVATE_MARKER.encode(), b"actor:owner"):
        assert private not in result.masked_payload
    assert package.artifact_ids == []
    assert "artifact:quality" in {item.reference_id for item in package.excluded}
    assert approval.bundle.records[0].symbol_id is None
    assert approval.selection in result.catalog.records
    assert approval.bundle.records[2] in result.catalog.records


@pytest.mark.parametrize("used", [None, -1, True, 101])
def test_budget_failure_keeps_critical_references_and_stops(inputs, used):
    result = build(inputs, measure_tokens=lambda _: used)
    assert result.package.completeness == "INCOMPLETE"
    assert result.package.dependency_ids == ["dependency:caller"]
    assert result.package.test_result_ids == ["test:frozen"]
    assert result.package.budget.used_tokens == (101 if used == 101 else None)
    assert result.masked_payload is None


def test_tokenizer_failure_does_not_expose_exception_text(inputs):
    def unavailable(_payload):
        raise RuntimeError(PRIVATE_MARKER)

    result = build(inputs, measure_tokens=unavailable)
    assert result.package.budget.measurement == "UNKNOWN"
    assert PRIVATE_MARKER not in str(result.package.reasons)
    assert result.masked_payload is None


def test_external_dynamic_edge_survives_as_unresolved_context(inputs):
    approval, java = inputs
    original = next(record for record in java.records if isinstance(record, DependencyEdge))
    dynamic = original.model_copy(update={
        "id": "dependency:dynamic",
        "from_symbol_id": "symbol:work-string",
        "to_symbol_id": None,
        "relationship": "UNKNOWN",
        "resolution": "UNRESOLVED",
        "reason": PRIVATE_MARKER,
    })
    graph = java.model_copy(update={"records": [*java.records, dynamic]})
    result = build((approval, graph))
    assert result.package.unresolved_dependency_ids == [dynamic.id]
    assert dynamic in result.catalog.records
    assert result.package.side_effect_status == "UNKNOWN"
    assert result.masked_payload is None


def test_missing_symbol_graph_or_effect_evidence_is_incomplete(inputs):
    approval, _ = inputs
    missing = build((approval, None))
    assert missing.package.target_symbol_id is None
    assert missing.package.missing_critical_ids == ["finding:approved", "location:selected"]
    uncovered = build(inputs, effect_evidence_id=None)
    assert uncovered.package.side_effect_status == "UNKNOWN"
    assert uncovered.package.completeness == "INCOMPLETE"


def test_source_bytes_and_graph_scope_are_checked(inputs):
    approval, java = inputs
    with pytest.raises(ContractViolation) as wrong_bytes:
        build((replace(approval, sources={**approval.sources, "Main.java": b"different"}), java))
    assert wrong_bytes.value.code == "SCOPE_MISMATCH"
    foreign_scope = java.scope.model_copy(update={"run_id": "run:foreign"})
    foreign = java.model_copy(update={
        "scope": foreign_scope,
        "records": [record.model_copy(update={"scope": foreign_scope}) for record in java.records],
    })
    with pytest.raises(ContractViolation) as wrong_scope:
        build((approval, foreign))
    assert wrong_scope.value.code == "SCOPE_MISMATCH"


def test_unapproved_finding_and_protected_target_are_rejected(inputs):
    approval, _ = inputs
    with pytest.raises(ContractViolation) as unapproved:
        build(inputs, finding_id="finding:foreign")
    assert unapproved.value.code == "FORBIDDEN_SCOPE"
    files = [
        file.model_copy(update={"frozen": True}) if file.path == "Main.java" else file
        for file in approval.bundle.files
    ]
    frozen = replace(approval, bundle=approval.bundle.model_copy(update={"files": files}))
    with pytest.raises(ContractViolation) as protected:
        build((frozen, None))
    assert protected.value.code == "FORBIDDEN_SCOPE"

def test_real_f04_graph_preserves_external_java_call(inputs, snapshot, java_adapter):
    approval, _ = inputs
    root, manifest, digest, _ = snapshot(approval.sources)
    scope = approval.bundle.scope
    java = analyze_snapshot(root, manifest, digest, scope, adapter=java_adapter).bundle
    assert java is not None
    ids_by_path = {file.path: file.id for file in java.files}
    compatible_files = [
        file.model_copy(update={"id": ids_by_path[file.path]}) for file in approval.bundle.files
    ]
    compatible_records = [
        record.model_copy(update={"file_id": ids_by_path[record.path]})
        if isinstance(record, SourceLocation) else record
        for record in approval.bundle.records
    ]
    baseline = approval.bundle.model_copy(
        update={"files": compatible_files, "records": compatible_records}
    )
    result = build((replace(approval, bundle=baseline), java), effect_evidence_id=None)
    catalog = {record.id: record for record in result.catalog.records}
    target = catalog[result.package.target_symbol_id]
    assert "Main.work(" in target.signature and "String" in target.signature
    assert any(
        isinstance(catalog[identifier], Symbol)
        and "Helper.invoke(" in catalog[identifier].signature
        for identifier in result.package.caller_symbol_ids
    )
    external = [catalog[identifier] for identifier in result.package.unresolved_dependency_ids]
    assert any("String.length(" in catalog[edge.to_symbol_id].signature for edge in external)
    assert result.package.completeness == "INCOMPLETE"
    assert result.masked_payload is None

def test_missing_contract_metadata_prevents_complete_context(inputs):
    approval, java = inputs
    records = [
        record.model_copy(update={"signature": None, "public_api": None})
        if record.id == "symbol:work-string" else record
        for record in java.records
    ]
    incomplete = java.model_copy(update={"records": records})
    result = build((approval, incomplete))
    assert result.package.completeness == "INCOMPLETE"
    assert result.package.missing_critical_ids == ["symbol:work-string"]
    assert result.masked_payload is None
