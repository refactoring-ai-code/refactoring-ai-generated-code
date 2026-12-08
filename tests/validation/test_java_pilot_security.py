"""Real offline security coverage for the sealed Java pilot."""

import os
from pathlib import Path

from backend.analyzers.security.scanners import TOOLS, scan_tool
from backend.validation.test_adapters.java_pilot import FIXED_TEST, POM, SOURCE

_ROOT = Path(__file__).resolve().parents[2]


def test_sealed_java_inventory_has_real_offline_security_coverage(tmp_path):
    cache = Path(os.environ["GENESIS_OSV_CACHE"])
    sources = {
        "Inventory.java": (_ROOT / SOURCE).read_bytes(),
        "InventoryTest.java": (_ROOT / FIXED_TEST).read_bytes(),
        "pom.xml": (_ROOT / POM).read_bytes(),
    }
    receipts = {tool: scan_tool(tool, tmp_path, sources, cache) for tool in TOOLS}
    assert all(
        receipt.status == "COMPLETED" and receipt.version and receipt.config_sha256
        for receipt in receipts.values()
    ), [(tool, receipt.status, receipt.reason) for tool, receipt in receipts.items()]
    assert receipts["semgrep"].included == ("Inventory.java", "InventoryTest.java")
    assert receipts["osv-scanner"].included == ("pom.xml",)


def test_java_rule_and_missing_maven_cache_are_observable(tmp_path):
    sources = {
        "RandomExample.java": (
            b"class RandomExample { Object sample() { return new java.util.Random(); } }\n"
        ),
        "pom.xml": (_ROOT / POM).read_bytes(),
    }
    java = scan_tool("semgrep", tmp_path, sources, None)
    assert java.status == "COMPLETED", java.reason
    assert [(item.rule, item.path) for item in java.observations] == [
        ("genesis.java.insecure-random", "RandomExample.java"),
    ]
    maven = scan_tool("osv-scanner", tmp_path, sources, None)
    assert maven.included == ("pom.xml",)
    assert maven.status == "INCOMPLETE"
