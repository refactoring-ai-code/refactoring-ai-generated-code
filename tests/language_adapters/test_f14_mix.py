"""Route the actual seven adapters on one verified mixed snapshot."""

import json
from pathlib import Path
from types import SimpleNamespace

from backend.api.issue_analysis import _gate_bundle
from backend.core.schemas.models import Capability, LanguageAdapterCapabilities
from backend.core.schemas.validation import validate_bundle
from backend.language_adapters.analysis import analyze_snapshot
from backend.language_adapters.router import route

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/e2e/fixtures/f14-mix/web-python"


def test_mixed_snapshot_routes_and_reports_components(snapshot, java_adapter):
    files = {
        path.relative_to(FIXTURE).as_posix(): path.read_bytes()
        for path in FIXTURE.rglob("*") if path.is_file()
    }
    files.update({
        "java/pom.xml": b"<project/>",
        "java/Main.java": b"class Main { int score() { return 1; } }",
        "dotnet/Fixture.csproj": b"<Project/>",
        "dotnet/Score.cs": b"public class Score { public int Value() => 1; }",
        "go/go.mod": b"module example.org/mix\n",
        "go/score.go": b"package score\nfunc Value() int { return 1 }\n",
        "cpp/CMakeLists.txt": b"cmake_minimum_required(VERSION 3.20)\n",
        "cpp/score.cpp": b"int value() { return 1; }\n",
    })
    root, manifest, digest, scope = snapshot(files)
    expected = {
        ("java", "JAVA"): "adapter:java-javaparser",
        ("service", "PYTHON"): "adapter:python-ast-libcst",
        ("client", "JAVASCRIPT"): "adapter:javascript-ts-compiler",
        ("web", "TYPESCRIPT"): "adapter:typescript-ts-compiler",
        ("ui", "TYPESCRIPT"): "adapter:typescript-ts-compiler",
        ("dotnet", "CSHARP"): "adapter:csharp-roslyn",
        ("go", "GO"): "adapter:go-parser-types",
        ("cpp", "CPP"): "adapter:cpp-clang",
    }
    plan = route(manifest)
    assert plan.mixed_language
    assert {(item.root, item.language): item.adapter_id for item in plan.components} == expected
    result = analyze_snapshot(root, manifest, digest, scope, adapter=java_adapter)
    assert result.plan == plan and result.bundle is not None
    projected = _gate_bundle(result.bundle, SimpleNamespace(evidence=None))
    records = {item.id: item for item in projected.records}
    declarations = {
        item.component_id: item for item in records.values()
        if isinstance(item, LanguageAdapterCapabilities)
    }
    assert set(declarations) == {component.component_id for component in plan.components}
    for component in plan.components:
        declaration = declarations[component.component_id]
        caps = {records[record_id].capability: records[record_id]
                for record_id in declaration.capability_ids}
        assert all(isinstance(cap, Capability) for cap in caps.values())
        assert declaration.adapter_id == component.adapter_id
        assert caps["test"].status != "SUPPORTED"
        assert caps["coverage"].status != "SUPPORTED"
        if component.root == "cpp":
            # The missing compilation database is an explicit unverified context.
            assert caps["parse"].reason or caps["parse"].limitations
        elif component.language in {"JAVA", "PYTHON", "JAVASCRIPT", "TYPESCRIPT"}:
            assert caps["parse"].status == "SUPPORTED"


def test_explorer_projection_keeps_capabilities_alongside_findings():
    payload = json.loads((ROOT / "frontend/src/contracts/result.json").read_text(encoding="utf-8"))
    bundle = payload["data"]
    kinds = {"Capability", "LanguageAdapterCapabilities", "Finding", "SourceLocation", "Evidence"}
    bundle["records"] = [record for record in bundle["records"] if record["kind"] in kinds]
    bundle.update(mode="INTERCHANGE", attempts=[], test_suites=[])
    for record in bundle["records"]:
        if record["kind"] == "SourceLocation":
            record["symbol_id"] = None
        elif record["kind"] == "Evidence":
            record["symbol_ids"] = []
    original = validate_bundle(bundle)
    projected = _gate_bundle(original, SimpleNamespace(evidence=None))
    assert {record.id for record in projected.records if record.kind == "Finding"} == {
        record.id for record in original.records if record.kind == "Finding"
    }
    before = {record.id for record in original.records if record.kind in kinds - {
        "Finding", "SourceLocation", "Evidence",
    }}
    after = {record.id for record in projected.records if record.kind in kinds - {
        "Finding", "SourceLocation", "Evidence",
    }}
    assert before and before == after
