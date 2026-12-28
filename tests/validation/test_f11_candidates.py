"""F11 candidate admission, isolation, independent gates and the real Java pilot."""

import json
import os
from dataclasses import replace
from difflib import unified_diff
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

import pytest
import rfc8785

from backend.analyzers.quality.runner import ToolRun
from backend.analyzers.security.scanners import Observation, Receipt
from backend.analyzers.security.snapshot import git_tree_id
from backend.api.issue_selection import IssueSelections
from backend.core.schemas.models import Artifact, Attempt, ContractBundle, PatchCandidate, Scope
from backend.core.schemas.validation import (
    PatchPolicy,
    canonical_sha256,
    finding_fingerprint,
    metric_comparison_key,
    selection_fingerprint,
    validate_bundle,
)
from backend.core.workflow import Mutation, State, Workflow
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits, redact_source, validate_diff
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.candidates import analysis
from backend.validation.candidates.pilot import JavaPilot
from backend.validation.candidates.service import CandidateValidator
from backend.validation.sandbox.docker import DockerSandbox, RuntimeResult
from backend.validation.sandbox.reports import JavaReports
from backend.validation.sandbox.service import FrozenTests, SandboxWorker, _outcome
from backend.validation.test_adapters.java_pilot import FIXED_TEST, POM, SOURCE

_ROOT = Path(__file__).resolve().parents[2]
_CHAR = Path(__file__).with_name("characterization")
_ACTOR = "actor:f11-candidate"
_POLICY = "f11-candidate-v1"
_SRC = "src/main/java/org/genesis/pilot/Inventory.java"
_TEST = "src/test/java/org/genesis/pilot/InventoryTest.java"
_CONFIG, _ENV = "c" * 64, "e" * 64
_TOOL = ToolRun("pmd", "7.0.0", _CONFIG, _ENV, "21")
_RULE = "pmd/java/bestpractices/UnusedLocalVariable"
_BEFORE = b"int remaining = available - quantity;"
_AFTER = b"int remaining = (available - quantity);"
_BROKEN = b"int remaining = available + quantity;"


class QualityReports:
    def __init__(self, line, mode):
        self.line = line
        self.mode = mode
        self.inputs = []

    def run(self, root, paths):
        source = (root / _SRC).read_bytes()
        assert paths == (_SRC,)
        self.inputs.append(source)
        candidate = _BEFORE not in source
        body = (
            f'<file name="{_SRC}"><violation rule="UnusedLocalVariable" ruleset="Best Practices"'
            f' beginline="{self.line}" begincolumn="9" endline="{self.line}" endcolumn="46" />'
            '</file>'
        ) if not candidate or self.mode == "unchanged" else ""
        raw = f'<pmd version="{_TOOL.version}">{body}</pmd>'.encode()
        config = "9" * 64 if candidate and self.mode == "different-rules" else _CONFIG
        return (replace(_TOOL, config_sha256=config, raw=raw,
                        report_sha256=sha256(raw).hexdigest()),)


class SandboxReports:
    def __init__(self, mode):
        self.mode = mode
        self.calls = []

    def execute(self, payload, *, collect_java_reports=False):
        self.calls.append(json.loads(payload[4:]))
        opts = dict(engine_version="28.0", environment_sha256=_ENV, container_exit_code=0)
        good = RuntimeResult("COMPLETED", "COMMAND_EXITED_ZERO", **opts)
        if not collect_java_reports:
            return good
        candidate = len(self.calls) == 3
        if candidate and self.mode == "missing-tests":
            return good
        failure = candidate and self.mode == "regression"
        lost = candidate and self.mode == "coverage-loss"
        junit = (
            f'<testsuite tests="1" errors="0" failures="{int(failure)}" skipped="0">'
            '<testcase classname="InventoryTest" name="preservesBehavior">'
            f'{"<failure/>" if failure else ""}</testcase></testsuite>'
        ).encode()
        jacoco = (
            '<report><package name="org/genesis/pilot"><sourcefile name="Inventory.java">'
            f'<line nr="1" ci="1" mi="0"/><line nr="2" ci="{int(not lost)}" mi="{int(lost)}"/>'
            f'<counter type="LINE" covered="{2 - int(lost)}" missed="{int(lost)}"/>'
            '</sourcefile></package></report>'
        ).encode()
        return replace(
            good, status="FAILED" if failure else "COMPLETED",
            reason="COMMAND_EXITED_NONZERO" if failure else "COMMAND_EXITED_ZERO",
            container_exit_code=20 if failure else 0, report_status="COLLECTED",
            java_reports=JavaReports((junit,), jacoco),
        )


def _frozen(real):
    if real:
        manifest = (_CHAR / "frozen-suite.json").read_bytes()
    else:
        manifest = rfc8785.dumps({
            "case_ids": ["case:" + canonical_sha256(["InventoryTest", "preservesBehavior"])],
            "files": [{"path": FIXED_TEST, "sha256": sha256((_ROOT / FIXED_TEST).read_bytes())
                      .hexdigest()}],
        })
    digest = sha256(manifest).hexdigest()
    fixture = ContractBundle.model_validate_json(
        (_ROOT / "tests/contracts/fixtures/core.json").read_bytes(),
    )
    suite = fixture.test_suites[0].model_copy(update={
        "id": f"suite:{digest}", "sha256": digest, "case_ids": json.loads(manifest)["case_ids"],
    })
    return fixture, FrozenTests(suite, manifest)


@pytest.fixture
def prepare(tmp_path, monkeypatch):
    engine = state_engine(tmp_path / "state.db")
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)

    def make(mode="success", *, real=False, replacement=_AFTER, retry=False,
             selection_fixture=None):
        fixed_test = FIXED_TEST if retry else _TEST
        data = {_SRC: (_ROOT / SOURCE).read_bytes(), "pom.xml": (_ROOT / POM).read_bytes(),
                fixed_test: (_ROOT / FIXED_TEST).read_bytes()}
        intake = Intake()
        for path, raw in data.items():
            intake.add_bytes(intake.register(path), raw)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = retry
        saved = snapshots.create(
            intake.finish(), "folder", "java", decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, _POLICY), 1), Mutation(_ACTOR, "f11-snapshot"),
        )
        scope = Scope(
            version_id=saved["version_id"], project_id=saved["project_id"],
            baseline_sha256=saved["manifest_sha256"], analysis_id="analysis:f11",
            run_id="run:f11", source_revision=git_tree_id(data),
        )
        Workflow(engine).create_run(scope, Mutation(_ACTOR, "f11-run"))
        fixture, frozen = _frozen(real or retry)
        template = {item.id: item for item in fixture.records}
        base = {"scope": scope, "subject_sha256": scope.baseline_sha256}
        file = fixture.files[0].model_copy(update={
            "id": "file:f11-source", "path": _SRC, "sha256": sha256(data[_SRC]).hexdigest(),
            "subject_sha256": scope.baseline_sha256, "frozen": False, "protected_test": False,
        })
        line = next(i for i, raw in enumerate(data[_SRC].splitlines(), 1) if _BEFORE in raw)
        loc = template["location:main"].model_copy(update={
            **base, "file_id": file.id, "path": file.path, "file_sha256": file.sha256,
            "start_line": line, "end_line": line, "start_column": 9, "end_column": 46,
            "symbol_id": None,
        })
        quality_proof = template["evidence:analysis"].model_copy(update={
            **base, "tool": template["evidence:analysis"].tool.model_copy(
                update=_TOOL.provenance(),
            ), "location_ids": [loc.id], "symbol_ids": [],
        })
        target = template["finding:quality"].model_copy(update={
            **base, "rule_id": _RULE, "tool": quality_proof.tool, "location_ids": [loc.id],
        })
        test_proof = template["evidence:tests"].model_copy(update={
            **base, "location_ids": [], "symbol_ids": [],
        })
        test = template["test:baseline"].model_copy(update={
            **base, "suite_id": frozen.suite.id, "suite_sha256": frozen.suite.sha256,
            "passed": len(frozen.suite.case_ids), "total": len(frozen.suite.case_ids),
        })
        snapshot = template["selection:first"].snapshots[0].model_copy(update={
            "fingerprint": finding_fingerprint(target),
        })
        selection = template["selection:first"].model_copy(update={
            **base, "actor_id": _ACTOR, "snapshots": [snapshot],
            "fingerprint": selection_fingerprint(scope, [snapshot]),
        })
        metric_data = template["metric:baseline"].comparison.model_copy(update={
            "tool": target.tool, "environment_sha256": _ENV,
            "rule_set_version": "genesis-java-quality-v1",
            "measurement_scope_sha256": canonical_sha256({
                "language": "JAVA", "paths": [_SRC], "definition": "pmd_finding_count",
            }),
        })
        metric = template["metric:baseline"].model_copy(update={
            **base, "name": "pmd_finding_count", "comparison": metric_data, "value": 1.0,
        })
        metric = metric.model_copy(update={"comparison_key": metric_comparison_key(metric)})
        bundle = fixture.model_copy(update={
            "scope": scope, "files": [file], "attempts": [], "test_suites": [frozen.suite],
            "artifacts": [item for item in fixture.artifacts
                          if item.id in {quality_proof.artifact_id, test_proof.artifact_id}],
            "records": [loc, quality_proof, target, test_proof, test, selection, metric],
        })
        if retry:
            bundle = _approve_retry_fixture(
                snapshots, fixture, bundle, selection, frozen, data, selection_fixture,
            )
        requested = data[_SRC].replace(_BEFORE, replacement)
        diff = "".join(unified_diff(
            data[_SRC].decode().splitlines(keepends=True), requested.decode().splitlines(True),
            "a/input.java", "b/input.java",
        ))
        rendered, changes = validate_diff(
            diff, {"input.java": redact_source(file, data[_SRC], frozenset())}, Limits(),
        )
        artifact = Artifact(id="artifact:f11-diff", sha256=sha256(rendered).hexdigest(),
                            media_type="text/x-diff", redaction="MASKED")
        attempt = Attempt(
            id="attempt:f11", job_id="job:f11", number=1, started=True,
            execution_status="COMPLETED", reason=None, failure_kind=None, evidence_ids=[],
            artifact_ids=[artifact.id],
        )
        candidate = PatchCandidate.model_validate({
            **template["patch:first"].model_dump(mode="python"), **base,
            "job_id": attempt.job_id, "attempt_id": attempt.id, "diff_artifact_id": artifact.id,
            "diff_sha256": artifact.sha256, "output_snapshot_sha256": None,
            "output_manifest_artifact_id": None, "output_snapshot_reason": "Pending validation.",
            "allowed_paths": [_SRC], "changed_files": changes, "validation_ids": [],
            "security_finding_ids": [], "security_status": "NOT_RUN",
            "behavior_status": "UNVERIFIED", "quality_outcome": "NOT_COMPARABLE",
            "applicability": "UNVERIFIED", "rejection_reasons": ["Pending validation."],
        })
        draft = PatchDraft(candidate, attempt, artifact, rendered, "Synthetic candidate.", 1, 1,
                           "1" * 64)
        policy = PatchPolicy(scope, (_SRC,), (file,), (frozen.suite,))

        def scan(tool, _root, sources, _cache):
            new_observation = (
                mode == "new-risk" and tool == "gitleaks" and _BEFORE not in sources[_SRC]
            )
            unavailable = mode == "scanner-missing" and tool == "semgrep"
            return Receipt(
                tool, None if unavailable else "1.0", None if unavailable else _CONFIG,
                (_SRC,), 2, "UNAVAILABLE" if unavailable else "COMPLETED",
                "Fixture scanner unavailable." if unavailable else None,
                (Observation("fixture-risk", _SRC, (0, 7)),) if new_observation else (),
            )

        monkeypatch.setattr(analysis, "scan_tool", scan)
        if real:
            image = os.environ.get("GENESIS_TEST_SANDBOX_IMAGE_ID")
            assert image, "GENESIS_TEST_SANDBOX_IMAGE_ID is required for real F11 acceptance"
            runtime = DockerSandbox(image)
        else:
            runtime = SandboxReports(mode)
        quality = QualityReports(line, mode)
        service = CandidateValidator(SandboxWorker(snapshots, runtime, _POLICY), quality)
        java = JavaPilot(
            _SRC, "pom.xml", fixed_test, frozen,
            (_CHAR / "InventoryCharacterizationTest.java").read_bytes() if real or retry else None,
        )
        return service, bundle, draft, policy, java, snapshots.download(_ACTOR, scope.version_id)

    yield make
    engine.dispose()


def _approve_retry_fixture(snapshots, fixture, bundle, proposal, frozen, data, selection_fixture):
    scope = bundle.scope
    baseline = _outcome(
        scope, "test", RuntimeResult("COMPLETED", "CONTRACT_FIXTURE", "28.0", _ENV, 0),
        manifest=scope.baseline_sha256,
        source=canonical_sha256([{"path": path, "sha256": sha256(raw).hexdigest()}
                                 for path, raw in sorted(data.items())]),
        frozen=frozen.suite.sha256, behavior_status="PASSED",
    )
    proof = baseline.evidence.records[0]
    records = {record.id: record for record in bundle.records}
    symbol = next(record for record in fixture.records if record.id == "symbol:main").model_copy(
        update={"scope": scope, "subject_sha256": scope.baseline_sha256,
                "name": "Inventory.adjust", "signature": "int adjust(int,int)"},
    )
    quality = records["evidence:analysis"].model_copy(update={"symbol_ids": [symbol.id]})
    test = records["test:baseline"].model_copy(update={
        "tool": proof.tool, "environment_sha256": _ENV, "evidence_ids": [proof.id],
        "execution_status": "COMPLETED", "outcome": "PASSED", "reason": None,
    })
    frozen_file = bundle.files[0].model_copy(update={
        "id": "file:f11-frozen", "path": FIXED_TEST, "sha256": sha256(data[FIXED_TEST]).hexdigest(),
        "frozen": True, "protected_test": True,
    })
    trusted = bundle.model_copy(update={
        "mode": "INTERCHANGE",
        "files": [*bundle.files, frozen_file],
        "artifacts": [*bundle.artifacts, *baseline.evidence.artifacts],
        "records": [records["location:main"], quality, records["finding:quality"], proof, test,
                    records["metric:baseline"], symbol],
    })
    if selection_fixture is not None:
        trusted, proposal = selection_fixture(trusted, proposal, data[_SRC])
    workflow = Workflow(snapshots.engine)
    for before, after in pairwise(
        (State.UPLOADED, State.BASELINE_CREATED, State.LANGUAGE_ROUTED, State.ANALYZING)
    ):
        workflow.transition(scope.run_id, before, after, Mutation(_ACTOR, f"retry-{after}"))
    selections = IssueSelections(snapshots)
    assert selections.publish(_ACTOR, trusted, baseline.receipt, frozen.manifest) == (
        State.AWAITING_ISSUE_SELECTION
    )
    return selections.select(scope.analysis_id, proposal, Mutation(_ACTOR, "f11-approve"))


def _validate(prepared, *, draft=None, pilot=True, actor=_ACTOR):
    service, base, admitted, policy, java, downloaded = prepared
    output = service.validate(
        actor_id=actor, baseline=base, draft=draft if draft is not None else admitted,
        policy=policy, quality_paths=(_SRC,), pilot=java if pilot else None,
    )
    assert service.sandbox.snapshots.download(_ACTOR, base.scope.version_id) == downloaded
    if output.bundle is not None:
        assert validate_bundle(output.bundle.model_dump(mode="json"), patch_policy=policy)
        for artifact in output.bundle.artifacts:
            if artifact.id in output.artifact_payloads:
                assert sha256(output.artifact_payloads[artifact.id]).hexdigest() == artifact.sha256
    return output


@pytest.mark.parametrize(("mode", "behavior", "quality", "security", "decision", "reason"), [
    ("success", "PASSED", "IMPROVED", "CLEAN", "APPLICABLE", None),
    ("regression", "FAILED", "IMPROVED", "CLEAN", "REJECTED", "REGRESSION"),
    ("unchanged", "PASSED", "UNCHANGED", "CLEAN", "REJECTED", "TARGET_NOT_IMPROVED"),
    ("different-rules", "PASSED", "NOT_COMPARABLE", "CLEAN", "UNVERIFIED",
     "QUALITY_NOT_COMPARABLE"),
    ("scanner-missing", "PASSED", "IMPROVED", "INCOMPLETE", "UNVERIFIED", "SECURITY_UNVERIFIED"),
    ("coverage-loss", "PASSED", "IMPROVED", "CLEAN", "REJECTED", "COVERAGE_LOSS"),
    ("new-risk", "PASSED", "IMPROVED", "FINDINGS", "REJECTED", "NEW_SECURITY_FINDINGS"),
    ("missing-tests", "UNVERIFIED", "IMPROVED", "CLEAN", "UNVERIFIED", "BEHAVIOR_UNVERIFIED"),
])
def test_independent_candidate_gates(prepare, mode, behavior, quality, security, decision, reason):
    prepared = prepare(mode)
    result = _validate(prepared)
    assert result.validation.build_status == "PASSED"
    assert (result.validation.behavior_status, result.validation.quality_outcome,
            result.validation.security_status) == (behavior, quality, security)
    assert result.applicability == decision
    assert reason is None or reason in result.reasons
    assert result.validation.subject_sha256 != prepared[1].scope.baseline_sha256


@pytest.mark.parametrize("tamper", ["diff", "scope", "hash", "v0"])
def test_invalid_candidate_stops_before_execution(prepare, tamper):
    prepared = prepare()
    draft = prepared[2]
    if tamper == "diff":
        diff = b"malformed but self-consistently hashed\n"
        digest = sha256(diff).hexdigest()
        draft = replace(draft, diff=diff, artifact=draft.artifact.model_copy(
            update={"sha256": digest},
        ), candidate=draft.candidate.model_copy(update={"diff_sha256": digest}))
    elif tamper == "scope":
        draft = replace(draft, candidate=draft.candidate.model_copy(
            update={"allowed_paths": [_SRC, _TEST]},
        ))
    elif tamper == "hash":
        change = draft.candidate.changed_files[0].model_copy(update={"after_sha256": "0" * 64})
        draft = replace(draft, candidate=draft.candidate.model_copy(
            update={"changed_files": [change]},
        ))
    else:
        draft = replace(draft, candidate=draft.candidate.model_copy(
            update={"subject_sha256": "0" * 64},
        ))
    result = _validate(prepared, draft=draft)
    assert result.applicability == "REJECTED"
    assert result.validation is None
    assert prepared[0].sandbox.runtime.calls == []


def test_frozen_suite_tampering_and_derivatives_remain_isolated(prepare):
    prepared = prepare()
    service, base, draft, policy, pilot, downloaded = prepared
    corrupted = replace(pilot, frozen=replace(pilot.frozen, manifest=pilot.frozen.manifest + b" "))
    first = _validate((service, base, draft, policy, corrupted, downloaded))
    assert first.validation.behavior_status == "UNVERIFIED"
    assert service.sandbox.runtime.calls == []

    second = _validate(prepared)
    assert second.applicability == "APPLICABLE"
    assert _BEFORE in service.quality.inputs[0] and _AFTER in service.quality.inputs[1]
    assert _BEFORE in service.quality.inputs[2] and _AFTER in service.quality.inputs[3]


def test_real_candidate_build_does_not_override_frozen_failure(prepare):
    fixture = prepare(real=True, replacement=_BROKEN)
    result = _validate(fixture)
    assert result.validation.build_status == "PASSED"
    assert result.validation.behavior_status == "FAILED"
    assert result.facts["baseline_tests"]["passed"] == 11
    assert result.facts["candidate_tests"]["failed"] > 0
    assert result.facts["candidate_tests"]["skipped"] == 0
    assert result.applicability == "REJECTED"
