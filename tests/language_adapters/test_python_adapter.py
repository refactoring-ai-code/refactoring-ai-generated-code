"""Python fixture analysis through the production routing and CIR entry point."""

from backend.language_adapters.analysis import analyze_snapshot
from backend.language_adapters.python import quality


def test_python_ast_libcst_ruff_and_uncertain_calls(snapshot, tmp_path):
    source = (
        "import os\r\n\r\n"
        "def helper(value):\r\n"
        "    return value + 1\r\n\r\n"
        "def main(obj):\r\n"
        f"    value = '{chr(0x1F600)}'; helper(1)\r\n"
        "    obj.action()\r\n"
        "    getattr(obj, 'helper')()\r\n"
        "    return value\r\n"
    ).encode()
    root, manifest, digest, scope = snapshot({"service/pyproject.toml": b"",
                                              "service/source.py": source})
    result = analyze_snapshot(root, manifest, digest, scope)
    records = result.bundle.records
    caps = {record.capability: record for record in records if record.kind == "Capability"}
    for name in ("parse", "symbol", "dependency", "quality"):
        assert caps[name].status == "SUPPORTED"
        assert caps[name].tool.version and caps[name].evidence_ids
    for name in ("test", "coverage", "safe_patch"):
        assert caps[name].status != "SUPPORTED" and not caps[name].evidence_ids
    assert result.plan.for_language("PYTHON")[0].path == "service/source.py"
    assert {record.name for record in records if record.kind == "Symbol"} == {"helper", "main"}
    edges = [record for record in records if record.kind == "DependencyEdge"]
    assert sum(edge.resolution == "RESOLVED" for edge in edges) == 1
    assert sum(edge.resolution == "UNRESOLVED" for edge in edges) == 3
    assert all(edge.reason for edge in edges if edge.to_symbol_id is None)
    assert result.report["files"][0]["ast_nodes"] > 0
    assert result.report["files"][0]["libcst"]["references"] == 4
    findings = [record for record in records if record.kind == "Finding"]
    assert "F401" in {finding.rule_id for finding in findings}
    assert all(finding.eligibility == "INELIGIBLE" for finding in findings)
    assert (root / "service/source.py").read_bytes() == source
    assert not list(tmp_path.rglob(".ruff_cache"))


def test_syntax_error_does_not_invent_symbols(snapshot):
    result = analyze_snapshot(*snapshot({"broken.py": b"def broken(:\n    pass\n"}))
    assert result.report["files"][0]["status"] == "SYNTAX_ERROR"
    assert result.report["files"][0]["line"] == 1
    assert not any(item.kind == "Symbol" for item in result.bundle.records)
    caps = {item.capability: item for item in result.bundle.records if item.kind == "Capability"}
    assert caps["parse"].confidence.value == 0
    assert caps["symbol"].status == caps["dependency"].status == "UNAVAILABLE"


def test_rebinding_and_decorators_are_not_proven_call_targets(snapshot):
    result = analyze_snapshot(*snapshot({"calls.py": b"""\
def target(): pass
target = dynamic
target()

@decorate
def wrapped(): pass
wrapped()
"""}))
    edges = [item for item in result.bundle.records if item.kind == "DependencyEdge"]
    assert len(edges) == 2
    assert all(item.resolution == "UNRESOLVED" for item in edges)


def test_missing_quality_tool_keeps_analysis_and_leaves_quality_unknown(snapshot, monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(quality, "_invoke", unavailable)
    result = analyze_snapshot(*snapshot({"available.py": b"def identity(value): return value\n"}))
    caps = {item.capability: item for item in result.bundle.records if item.kind == "Capability"}
    assert caps["parse"].status == caps["symbol"].status == "SUPPORTED"
    assert caps["quality"].status == "UNAVAILABLE" and caps["quality"].evidence_ids == []
    assert not any(item.kind == "Metric" for item in result.bundle.records)
