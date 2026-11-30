"""Exercise the actual scanner binaries installed by backend-checks."""

import json
import os
import re
import subprocess
from pathlib import Path


def run(*command: str, cwd: Path, env: dict[str, str] | None = None):
    return subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True, timeout=45,
    )


def test_gitleaks_redacts_synthetic_secret(tmp_path):
    assert run("gitleaks", "version", cwd=tmp_path).stdout.strip().removeprefix("v") == "8.30.1"
    sources = tmp_path / "sources"
    sources.mkdir()
    secret = "GENESIS_SMOKE_ONLY_194702"
    (sources / "sample.txt").write_text(f"synthetic-value={secret}\n", encoding="utf-8")

    rules = tmp_path / "gitleaks.toml"
    rules.write_text(
        """title = "Genesis scanner smoke"
[[rules]]
id = "genesis-smoke"
description = "Synthetic marker for installation verification"
regex = 'GENESIS_SMOKE_ONLY_[0-9]{6}'
""",
        encoding="utf-8",
    )
    report = tmp_path / "gitleaks.json"
    result = run(
        "gitleaks", "dir", "--config", str(rules), "--redact=100",
        "--report-format", "json", "--report-path", str(report), str(sources),
        cwd=tmp_path,
    )
    assert result.returncode == 1
    output = report.read_text(encoding="utf-8")
    assert secret not in (output + result.stdout + result.stderr)
    assert [finding["RuleID"] for finding in json.loads(output)] == ["genesis-smoke"]


def test_semgrep_runs_local_rule(tmp_path):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("SEMGREP_", "OTEL_"))
    }
    env["SEMGREP_SETTINGS_FILE"] = str(tmp_path / "settings.yml")
    env["SEMGREP_SEND_METRICS"] = "off"
    env["SEMGREP_ENABLE_VERSION_CHECK"] = "0"
    assert run("semgrep", "--version", cwd=tmp_path, env=env).stdout.strip() == "1.187.0"

    source = tmp_path / "sample.py"
    source.write_text('print("GENESIS_SMOKE_MARKER")\n', encoding="utf-8")
    rules = tmp_path / "semgrep.yml"
    rules.write_text(
        """rules:
  - id: genesis-smoke
    message: Synthetic installation marker
    languages: [python]
    severity: INFO
    pattern: print("GENESIS_SMOKE_MARKER")
""",
        encoding="utf-8",
    )
    result = run(
        "semgrep", "scan", "--disable-version-check", "--metrics=off", "--no-rewrite-rule-ids",
        "--json", "--config", str(rules), str(source), cwd=tmp_path, env=env,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert not report["errors"]
    assert [(item["check_id"], item["start"]["line"]) for item in report["results"]] == [
        ("genesis-smoke", 1),
    ]


def scan_osv(tmp_path, database):
    lockfile = tmp_path / "Cargo.lock"
    lockfile.write_text(
        """version = 3

[[package]]
name = "time"
version = "0.1.44"
source = "registry+https://github.com/rust-lang/crates.io-index"
""",
        encoding="utf-8",
    )
    env = {**os.environ, "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(database)}
    return run(
        "osv-scanner", "scan", "source", "--offline", "--format=json", f"--lockfile={lockfile}",
        cwd=tmp_path, env=env,
    )


def test_osv_scanner_matches_offline_advisory(tmp_path):
    version = run("osv-scanner", "--version", cwd=tmp_path)
    assert version.returncode == 0 and re.search(r"\b2\.7\.1\b", version.stdout)
    result = scan_osv(tmp_path, Path(os.environ["GENESIS_SCANNER_SMOKE_DB"]))
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    ids = {
        advisory["id"]
        for source in report["results"]
        for package in source["packages"]
        for advisory in package.get("vulnerabilities", [])
    }
    assert ids == {"RUSTSEC-2020-0071"}


def test_osv_scanner_errors_without_advisory_database(tmp_path):
    empty = tmp_path / "empty-osv-db"
    empty.mkdir()
    result = scan_osv(tmp_path, empty)
    assert result.returncode not in (0, 1)
    assert re.search(r"database|all\.zip", result.stdout + result.stderr, re.IGNORECASE)
