"""Run the real JS/TS compiler and ESLint through snapshot analysis."""

import pytest

from backend.core.schemas.coordinates import source_offsets
from backend.language_adapters.analysis import analyze_snapshot
from backend.language_adapters.javascript import adapter


@pytest.mark.parametrize(("extension", "language", "annotation"), [
    ("js", "JAVASCRIPT", ""),
    ("ts", "TYPESCRIPT", ": number"),
])
def test_static_tools_and_component_edges(snapshot, extension, language, annotation):
    source_path = f"app/main.{extension}"
    sources = {
        "app/package.json": b"{}",
        source_path: (
            f'import {{ clamp }} from "./math.{extension}";\r\n'
            'import external from "other-package";\r\n'
            'const smile = "😀"; debugger;\r\n'
            f"export function run(value{annotation}) {{ return clamp(value); }}\r\n"
            "export async function load(name) { return import(name); }\r\n"
        ).encode(),
        f"app/math.{extension}": (
            f"export function clamp(value{annotation}) {{ return value < 0 ? 0 : value; }}\n"
        ).encode(),
    }
    result = analyze_snapshot(*snapshot(sources))
    assert result.plan.for_language(language)
    records = result.bundle.records
    caps = {item.capability: item for item in records if item.kind == "Capability"}
    for name in ("parse", "symbol", "dependency", "quality"):
        assert caps[name].status == "SUPPORTED"
        assert caps[name].tool.version and caps[name].evidence_ids
    assert caps["parse"].tool.tool_id == "typescript-compiler"
    assert caps["quality"].tool.tool_id == "eslint"
    for name in ("test", "coverage", "safe_patch"):
        assert caps[name].status != "SUPPORTED"
    edges = [item for item in records if item.kind == "DependencyEdge"]
    assert len(edges) == 3
    assert sum(item.resolution == "RESOLVED" for item in edges) == 1
    assert {item.reason for item in edges if item.reason} == {
        "EXTERNAL_OR_UNRESOLVED_MODULE", "DYNAMIC_IMPORT",
    }
    finding, = (item for item in records if item.kind == "Finding")
    assert finding.rule_id == "no-debugger" and finding.eligibility == "INELIGIBLE"
    location = next(item for item in records if item.id == finding.location_ids[0])
    start, end = source_offsets(location, sources[source_path])
    assert sources[source_path].decode()[start:end] == "debugger;"
    metric, = (item for item in records if item.kind == "Metric")
    assert metric.value == 1 and metric.evidence_ids == finding.evidence_ids


@pytest.mark.parametrize("name", ["bad.js", "bad.ts"])
def test_broken_syntax_is_not_quality_or_symbol_evidence(snapshot, name):
    result = analyze_snapshot(*snapshot({name: b"function = {"}))
    assert result.report["files"][0]["status"] == "SYNTAX_ERROR"
    caps = {item.capability: item for item in result.bundle.records if item.kind == "Capability"}
    assert caps["parse"].confidence.value == 0
    for name in ("symbol", "dependency", "quality"):
        assert caps[name].status == "UNAVAILABLE"
    assert not any(item.kind in ("Finding", "Metric", "Symbol") for item in result.bundle.records)


def test_module_in_another_package_is_not_resolved(snapshot):
    result = analyze_snapshot(*snapshot({
        "a/package.json": b"{}",
        "a/main.js": b"import { thing } from '../b/main.js'; export const x = thing;",
        "b/package.json": b"{}",
        "b/main.js": b"export const thing = 3;",
    }))
    edge, = (item for item in result.bundle.records if item.kind == "DependencyEdge")
    assert edge.resolution == "UNRESOLVED" and edge.to_symbol_id is None


def test_missing_runtime_stays_unavailable(snapshot, monkeypatch):
    monkeypatch.setattr(adapter.shutil, "which", lambda _name: None)
    result = analyze_snapshot(*snapshot({"main.ts": b"const answer: number = 42;"}))
    assert result.report["files"][0]["status"] == "UNAVAILABLE"
    caps = {item.capability: item for item in result.bundle.records if item.kind == "Capability"}
    for name in ("parse", "symbol", "dependency", "quality", "test", "coverage"):
        assert caps[name].status == "UNAVAILABLE" and not caps[name].evidence_ids
