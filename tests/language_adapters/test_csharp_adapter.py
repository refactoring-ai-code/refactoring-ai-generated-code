"""Exercise actual Roslyn analysis through the CIR snapshot entry point."""

from backend.core.schemas.coordinates import source_offsets
from backend.language_adapters.analysis import analyze_snapshot
from backend.language_adapters.csharp import adapter


def _caps(result):
    return {
        record.capability: record
        for record in result.bundle.records
        if record.kind == "Capability" and record.language == "CSHARP"
    }


def test_roslyn_declares_resolves_and_measures_unicode(snapshot):
    path = "calc/src/Calculator.cs"
    sources = {
        "calc/Fixture.csproj": b"<Project />",
        path: (
            'public static class Calculator { static string marker = "🌍"; '
            "public static int Clamp(int n) { int unused = 1; return MathHelper.Limit(n); } }\r\n"
        ).encode(),
        "calc/src/MathHelper.cs": (
            b"public static class MathHelper { public static int Limit(int n) => n; }"
        ),
    }
    result = analyze_snapshot(*snapshot(sources))
    caps = _caps(result)
    for name in ("parse", "symbol", "dependency", "quality"):
        assert caps[name].status == "SUPPORTED", result.report
        assert caps[name].tool.tool_id == "roslyn" and caps[name].evidence_ids
    assert caps["safe_patch"].status == "UNAVAILABLE"
    records = {record.id: record for record in result.bundle.records}
    (method,) = (
        item for item in records.values() if item.kind == "Symbol" and item.name == "Clamp"
    )
    location = records[method.location_id]
    start, end = source_offsets(location, sources[path])
    assert sources[path].decode()[start:end] == "Clamp"
    assert location.start_column == sources[path].decode().index("Clamp") + 1
    extent, = [
        item for item in records.values()
        if item.kind == "SourceLocation" and item.symbol_id == method.id and item.id != location.id
    ]
    start, end = source_offsets(extent, sources[path])
    assert sources[path].decode()[start:end] == (
        "public static int Clamp(int n) { int unused = 1; return MathHelper.Limit(n); }"
    )
    edges = [item for item in records.values() if item.kind == "DependencyEdge"]
    assert any(
        item.resolution == "RESOLVED"
        and item.relationship == "CALL"
        and records[item.to_symbol_id].name == "Limit"
        for item in edges
    )
    assert any(
        item.kind == "Finding" and item.rule_id == "CS0219" and item.eligibility == "ELIGIBLE"
        for item in records.values()
    )


def test_roslyn_outside_missing_dynamic_and_ambiguous_never_have_targets(snapshot):
    result = analyze_snapshot(
        *snapshot(
            {
                "app/Fixture.csproj": b"<Project />",
                "app/a.cs": b"""
            public class A {
                public void Pick(string x) {}
                public void Pick(System.Text.StringBuilder x) {}
                public void Go(dynamic x) {
                    System.Console.WriteLine(1);
                    x.Invoke();
                    Missing.Go();
                    Pick(null);
                }
            }
        """,
                "outside/b.cs": b"public class Missing { public static void Go() {} }",
            }
        )
    )
    calls = [
        row
        for row in result.bundle.records
        if row.kind == "DependencyEdge" and row.relationship == "CALL"
    ]
    assert len(calls) == 4
    assert all(row.resolution == "UNRESOLVED" and row.to_symbol_id is None for row in calls)
    assert any(row.reason == "OUTSIDE_OBSERVED_SOURCE" for row in calls)
    assert any(row.reason == "DYNAMIC_REFERENCE" for row in calls)
    component = next(item for item in result.plan.components if item.root == "app")
    quality = next(
        item
        for item in result.bundle.records
        if item.kind == "Capability"
        and item.capability == "quality"
        and item.component_id == component.component_id
    )
    assert quality.status == "UNAVAILABLE"


def test_roslyn_syntax_and_unavailable_sdk_are_explicit(snapshot, monkeypatch):
    source = {"bad.cs": b"public class {"}
    result = analyze_snapshot(*snapshot(source))
    assert _caps(result)["parse"].confidence.value == 0
    assert _caps(result)["symbol"].status == "UNAVAILABLE"
    monkeypatch.setattr(adapter.shutil, "which", lambda _name: None)
    result = analyze_snapshot(*snapshot({"valid.cs": b"public class A {}"}))
    assert _caps(result)["parse"].reason == "DOTNET_SDK_UNAVAILABLE"
    assert not _caps(result)["parse"].evidence_ids
