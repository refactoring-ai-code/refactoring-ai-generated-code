"""Real Go parser and type-checker observations over multiple module packages."""

from hashlib import sha256

from backend.language_adapters.go.adapter import module_inputs, run_sources, scalar_range
from backend.language_adapters.router import ROUTED, route


def test_go_resolves_module_imports_and_retains_uncertain_dynamic_calls():
    sources = {
        "app/go.mod": b"module example.org/app\n\ngo 1.26.0\n",
        "app/root.go": (
            'package app\nimport "example.org/app/lib"\n'
            "func Apply(fn func() int) int { /* ş🚀 */ return lib.Number() + fn() }\n"
        ).encode(),
        "app/lib/core.go": b"package lib\nfunc Number() int { return 4 }\n",
        "app/lib/package.json": b"{}",
        "go.work": b"go 1.26.0\nuse ./app\n",
    }
    manifest = {
        "files": [
            {
                "path": path,
                "sha256": sha256(raw).hexdigest(),
                "detected_language": "go" if path.endswith(".go") else "unknown",
            }
            for path, raw in sources.items()
        ],
    }
    plan = route(manifest)
    (component,) = plan.components
    assert component.root == "app"
    assert all(item.status == ROUTED for item in plan.for_language("GO"))
    admitted = {path: sources[path] for path in component.paths}
    module = module_inputs(admitted, sources)
    assert module["workspace"] == sha256(sources["go.work"]).hexdigest()
    report, reason = run_sources(admitted, module)
    assert report is not None, reason
    files = {item["Path"]: item for item in report["Files"]}
    edges = files["app/root.go"]["Edges"]
    assert {edge["Relationship"] for edge in edges if edge["Target"]} == {"IMPORT", "CALL"}
    (dynamic,) = [edge for edge in edges if edge["Reason"] == "DYNAMIC_CALL"]
    assert not dynamic["Target"]
    start, end = dynamic["Range"]
    assert sources["app/root.go"][start:end] == b"fn()"
    assert scalar_range(sources["app/root.go"], dynamic["Range"]) == (
        3,
        sources["app/root.go"].decode().splitlines()[2].index("fn()") + 1,
        3,
        sources["app/root.go"].decode().splitlines()[2].index("fn()") + 5,
    )


def test_missing_sdk_and_invalid_or_missing_module_are_explicit(monkeypatch):
    monkeypatch.delenv("GENESIS_GO_HELPER", raising=False)
    assert module_inputs(("app/root.go",), {}) is None
    assert run_sources({}, {}) == (None, "GO_SDK_OR_ANALYZER_UNAVAILABLE")
