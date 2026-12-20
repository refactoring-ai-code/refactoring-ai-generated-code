"""Observed component tests and coverage from one sealed mixed snapshot."""

import json
import os
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
import rfc8785

from backend.core.schemas.models import Capability, Metric, Scope
from backend.core.schemas.models import TestResult as ObservedTest
from backend.core.schemas.models import TestSuite as FrozenSuite
from backend.core.schemas.validation import canonical_sha256, validate_bundle
from backend.core.workflow import Mutation, Workflow
from backend.language_adapters.csharp.sandbox import TOOLCHAIN
from backend.language_adapters.go.sandbox import PROFILE_DIR
from backend.language_adapters.router import route
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.sandbox.docker import DockerSandbox, RuntimeResult
from backend.validation.sandbox.service import FrozenTests, SandboxWorker
from backend.validation.test_adapters.java_pilot import (
    FIXED_TEST,
    POM,
    SOURCE,
    UPLOADED_POM,
    UPLOADED_SOURCE,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/e2e/fixtures/f14-mix"
NATIVE = Path(__file__).with_name("fixtures")
ACTOR = "actor:f14-mix"
CONSENT = "f14-mix-v1"


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def mixed_snapshot(tmp_path_factory):
    raw = tree(FIXTURE / "web-python")
    raw.update({f"cpp/{path}": content for path, content in tree(NATIVE / "f14-cpp").items()})
    for prefix, directory, filenames in (
        ("dotnet", TOOLCHAIN, ("Fixture.csproj", "packages.lock.json")),
        ("dotnet/src", NATIVE / "f14-cs", ("Calculator.cs",)),
        ("dotnet/tests", NATIVE / "f14-cs", ("CalculatorTests.cs",)),
        ("go", PROFILE_DIR, ("go.mod", "go.sum")),
        ("go", NATIVE / "f14-go", ("normalize.go", "normalize_test.go")),
    ):
        raw.update({f"{prefix}/{name}": (directory / name).read_bytes() for name in filenames})
    raw["native/service-links.json"] = (FIXTURE / "native-services/service-links.json").read_bytes()
    raw.update({UPLOADED_POM: (ROOT / POM).read_bytes(),
                UPLOADED_SOURCE: (ROOT / SOURCE).read_bytes(),
                FIXED_TEST: (ROOT / FIXED_TEST).read_bytes()})
    engine = state_engine(tmp_path_factory.mktemp("mix") / "state.db")
    migrate_state(engine)
    try:
        snapshots = SourceSnapshots(engine)
        intake = Intake()
        for name, contents in raw.items():
            intake.add_bytes(intake.register(name), contents)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        saved = snapshots.create(
            intake.finish(), "folder", "java", decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, CONSENT), 1), Mutation(ACTOR, "snapshot-mix"),
        )
        scope = Scope(
            project_id=saved["project_id"], version_id=saved["version_id"],
            analysis_id="analysis:f14-mix", run_id="run:f14-mix",
            source_revision=os.getenv("GITHUB_SHA", "0" * 40),
            baseline_sha256=saved["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(ACTOR, "run-mix"))
        plan = route(snapshots.describe(ACTOR, scope.version_id)["manifest"])
        components = {component.root: component for component in plan.components}
        assert len(components) == len(plan.components)
        yield snapshots, scope, raw, components
    finally:
        engine.dispose()


def run(mixed_snapshot, runtime, operation="test", **kwargs):
    snapshots, scope, _, _ = mixed_snapshot
    return SandboxWorker(snapshots, runtime, CONSENT).execute(
        actor_id=ACTOR, scope=scope, operation=operation, argv=(), **kwargs,
    )


def seal(raw, path, names):
    case_ids = ["case:" + sha256(name.encode()).hexdigest() for name in names]
    manifest = rfc8785.dumps({
        "files": [{"path": path, "sha256": sha256(raw[path]).hexdigest()}],
        "case_ids": case_ids,
    })
    digest = sha256(manifest).hexdigest()
    suite = FrozenSuite(id=f"suite:{digest}", sha256=digest, case_ids=case_ids)
    return FrozenTests(suite, manifest)


class UnavailableRuntime:
    def __init__(self):
        self.files = None

    def execute(self, payload, **reports):
        assert any(reports.values())
        self.files = set(json.loads(payload[4:])["files"])
        return RuntimeResult("UNAVAILABLE", "SANDBOX_UNAVAILABLE")


def test_java_sends_only_sealed_component_and_keeps_unavailable_explicit(mixed_snapshot):
    _, _, raw, components = mixed_snapshot
    runtime = UnavailableRuntime()
    java = components[""]
    result = run(mixed_snapshot, runtime, "characterize", java_pilot=True, java_component=java)
    assert runtime.files == {POM, SOURCE, FIXED_TEST}
    assert result.result.reason == "SANDBOX_UNAVAILABLE"
    receipt = json.loads(result.receipt)
    assert receipt["behavior_status"] == "UNVERIFIED"
    assert receipt["source_sha256"] == canonical_sha256([
        {"path": path, "sha256": sha256(raw[path]).hexdigest()}
        for path in sorted((UPLOADED_POM, UPLOADED_SOURCE, FIXED_TEST))
    ])
    forged = replace(java, paths=(UPLOADED_SOURCE,))
    runtime = UnavailableRuntime()
    result = run(mixed_snapshot, runtime, "characterize", java_pilot=True, java_component=forged)
    assert runtime.files is None
    assert result.result.reason == "SOURCE_OR_FROZEN_INTEGRITY"


def test_python_receives_only_the_routed_component(mixed_snapshot):
    _, _, raw, components = mixed_snapshot
    path, names = known_suite("service")
    runtime = UnavailableRuntime()
    result = run(
        mixed_snapshot, runtime, frozen=seal(raw, path, names),
        python_component=components["service"],
    )
    expected = {
        "service/pyproject.toml", "service/score.py", "service/tests/test_score.py",
    }
    assert runtime.files == expected
    receipt = json.loads(result.receipt)
    assert receipt["source_sha256"] == canonical_sha256([
        {"path": item, "sha256": sha256(raw[item]).hexdigest()} for item in sorted(expected)
    ])
    assert receipt["behavior_status"] == "UNVERIFIED"


def test_react_and_native_boundaries_stay_unresolved(mixed_snapshot):
    _, _, raw, components = mixed_snapshot
    assert components["ui"].language == "TYPESCRIPT"
    assert b'fetch("/api/score")' in raw["ui/Score.tsx"]
    web_boundary = json.loads(raw["service-links.json"])
    native_boundary = json.loads(raw["native/service-links.json"])
    assert [edge["boundary"] for edge in native_boundary["observations"]] == [
        "HTTP response schema", "native ABI",
    ]
    for case in (web_boundary, native_boundary):
        assert case["resolution"] == "UNRESOLVED"
        for edge in case["observations"]:
            assert components[edge["from"]].language != components[edge["to"]].language


def known_suite(root):
    if root == "service":
        path = "service/tests/test_score.py"
        return path, [f"{path}::{name}" for name in ("test_negative", "test_positive")]
    if root in ("web", "client"):
        ext = "ts" if root == "web" else "js"
        path = f"tests/score.test.{ext}"
        return f"{root}/{path}", [f"{path}\0{name}" for name in ("negative", "positive")]
    if root == "dotnet":
        return "dotnet/tests/CalculatorTests.cs", [
            f"Genesis.Fixture.CalculatorTests.{case}" for case in ("Negative", "Nonnegative")
        ]
    if root == "go":
        return "go/normalize_test.go", [
            f"example.org/genesis/f14go/Test{case}" for case in ("Negative", "Nonnegative")
        ]
    assert root == "cpp"
    return "cpp/tests/test_main.cpp", ["disabled", "enabled"]


@pytest.mark.parametrize(("root", "profile", "coverage_tool"), [
    ("", "java", "jacoco"),
    ("service", "python", "coverage.py"),
    ("client", "jsts", "@vitest/coverage-v8"),
    ("web", "jsts", "@vitest/coverage-v8"),
    ("dotnet", "csharp", "coverlet.collector"),
    ("go", "go", "go-cover"),
    ("cpp", "cpp", "llvm-cov"),
])
def test_real_mixed_sandbox_component(mixed_snapshot, root, profile, coverage_tool):
    image = os.getenv("GENESIS_TEST_SANDBOX_IMAGE_ID")
    assert image, "The hosted F06 image is required for real toolchain evidence"
    runtime = DockerSandbox(image)
    _, scope, raw, components = mixed_snapshot
    component = components[root]
    if profile == "java":
        arguments = {"java_pilot": True, "java_component": component}
        characterization = run(mixed_snapshot, runtime, "characterize", **arguments)
        assert characterization.java is not None, json.loads(characterization.receipt)
        assert characterization.java.frozen_manifest is not None, characterization.java.facts
        suite, = characterization.evidence.test_suites
        frozen = FrozenTests(suite, characterization.java.frozen_manifest)
    else:
        path, names = known_suite(root)
        frozen = seal(raw, path, names)
        arguments = {f"{profile}_component": component}
    outcome = run(mixed_snapshot, runtime, frozen=frozen, **arguments)
    assert outcome.result.status == "COMPLETED", json.loads(outcome.receipt)
    proof = getattr(outcome, profile)
    assert proof is not None
    assert proof.facts["test"]["outcome"] == "PASSED", proof.facts
    assert proof.facts["test"]["skipped"] == 0
    assert proof.facts["coverage"]["percent"] is not None, proof.facts
    bundle = validate_bundle(outcome.evidence)
    assert bundle.scope == scope
    caps = {item.capability: item for item in bundle.records if isinstance(item, Capability)}
    assert caps["test"].component_id == caps["coverage"].component_id == component.component_id
    assert caps["test"].status == caps["coverage"].status == "SUPPORTED"
    assert caps["test"].tool.version and caps["coverage"].tool.version
    assert caps["coverage"].tool.tool_id == coverage_tool
    assert set(caps["test"].evidence_ids).isdisjoint(caps["coverage"].evidence_ids)
    tests = [item for item in bundle.records if isinstance(item, ObservedTest)]
    coverage = [
        item for item in bundle.records if isinstance(item, Metric) and item.unit == "PERCENT"
    ]
    assert any(item.suite_id == frozen.suite.id for item in tests)
    assert any(item.value == proof.facts["coverage"]["percent"] for item in coverage)
