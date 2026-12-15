"""Run bounded local scanner processes and admit only structured observations."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import tomllib
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
from selectors import EVENT_READ, DefaultSelector
from subprocess import DEVNULL, PIPE, Popen, TimeoutExpired
from time import monotonic

RULES = Path(__file__).resolve().parent
TOOLS = ("gitleaks", "semgrep", "osv-scanner")
SEMGREP_RULES = {
    "genesis.python.dynamic-evaluation",
    "genesis.javascript.dynamic-evaluation",
    "genesis.java.insecure-random",
    "genesis.csharp.insecure-random",
    "genesis.go.tls-skip-verification",
    "genesis.cpp.unbounded-input",
}
SEMGREP_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts", ".java", ".cs", ".go",
    ".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx",
}
LOCKS = {
    "Cargo.lock": "crates.io",
    "package-lock.json": "npm",
    "requirements.txt": "PyPI",
    "uv.lock": "PyPI",
    "go.mod": "Go",
    "pom.xml": "Maven",
    "packages.lock.json": "NuGet",
    "cpp-dependencies.spdx.json": "Debian:13",
}
MAX_REPORT = 2 * 1024 * 1024
MAX_FINDINGS = 500
VERSION = re.compile(r"(?m)^(?:osv-scanner version:\s*)?v?(\d+\.\d+\.\d+)\s*$")
RULE_ID = re.compile(r"[a-z][a-z0-9-]{0,78}")
ADVISORY_ID = re.compile(
    r"(?:RUSTSEC|GHSA|CVE|GO|PYSEC|OSV|MAL|GMS|SNYK|RLSA|NPM|ASB|UBUNTU|DEBIAN-CVE|DSA|DLA)"
    r"-[0-9A-Za-z-]{1,80}"
)


@dataclass(frozen=True)
class Observation:
    rule: str
    path: str
    offsets: tuple[int, int] | None = None


@dataclass(frozen=True)
class Receipt:
    tool: str
    version: str | None
    config_sha256: str | None
    included: tuple[str, ...]
    excluded: int
    status: str
    reason: str | None
    observations: tuple[Observation, ...] = ()


class OutputError(ValueError):
    """The tool did not produce a bounded, recognized report."""


def process(argv: list[str], root: Path, env: dict[str, str], timeout: int = 20):
    deadline = monotonic() + timeout
    output = bytearray()
    with Popen(
        argv, cwd=root, env=env, stdin=DEVNULL, stdout=PIPE, stderr=DEVNULL,
        start_new_session=True,
    ) as child, DefaultSelector() as selector:
        assert child.stdout is not None
        selector.register(child.stdout, EVENT_READ)
        try:
            while True:
                remaining = deadline - monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise TimeoutExpired(argv[0], timeout)
                chunk = os.read(child.stdout.fileno(), 65536)
                if not chunk:
                    break
                output.extend(chunk)
                if len(output) > MAX_REPORT:
                    raise OutputError
            remaining = max(0, deadline - monotonic())
            return child.wait(timeout=remaining), bytes(output)
        except (TimeoutExpired, OutputError):
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise


def _stage(root: Path, tool: str, sources: dict[str, bytes]) -> dict[str, str]:
    staged = {}
    for n, (path, raw) in enumerate(sorted(sources.items())):
        name = Path(path)
        if tool == "semgrep" and name.suffix not in SEMGREP_EXT:
            continue
        if tool == "osv-scanner" and name.name not in LOCKS:
            continue
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if b"\0" in raw:
            continue
        if tool == "osv-scanner":
            target = root / f"lock-{n}" / name.name
            target.parent.mkdir()
        else:
            suffix = name.suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,12}", name.suffix) else ".txt"
            target = root / f"source-{n}{suffix}"
        target.write_bytes(raw)
        staged[str(target)] = path
    return staged


def _path(value: str, root: Path, staged: dict[str, str]) -> str:
    if not isinstance(value, str):
        raise OutputError
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        return staged[str(candidate)]
    except KeyError:
        raise OutputError from None


def _parsed(tool: str, root: Path, staged: dict[str, str], obj) -> tuple[Observation, ...]:
    findings = set()
    if tool == "gitleaks":
        if not isinstance(obj, list):
            raise OutputError
        for item in obj:
            rule = item["RuleID"]
            if not RULE_ID.fullmatch(rule):
                raise OutputError
            findings.add(Observation(rule, _path(item["File"], root, staged)))
    elif tool == "semgrep":
        if obj["errors"] or not isinstance(obj["results"], list):
            raise OutputError
        reviewed = {_path(path, root, staged) for path in obj["paths"]["scanned"]}
        if reviewed != set(staged.values()):
            raise OutputError
        for item in obj["results"]:
            rule = item["check_id"]
            if rule not in SEMGREP_RULES:
                raise OutputError
            start, end = item["start"]["offset"], item["end"]["offset"]
            offsets = (start, end) if type(start) is int and type(end) is int else None
            findings.add(Observation(rule, _path(item["path"], root, staged), offsets))
    else:
        if not isinstance(obj["results"], list):
            raise OutputError
        covered = set()
        for result in obj["results"]:
            path = _path(result["source"]["path"], root, staged)
            covered.add(path)
            for package in result["packages"]:
                for advisory in package.get("vulnerabilities", []):
                    rule = advisory["id"]
                    if not ADVISORY_ID.fullmatch(rule):
                        raise OutputError
                    findings.add(Observation(rule, path))
        if covered != set(staged.values()):
            raise OutputError
    if len(findings) > MAX_FINDINGS:
        raise OutputError
    return tuple(sorted(findings, key=lambda x: (x.path, x.rule, x.offsets or (0, 0))))


def _advisories(cache: Path | None, paths: tuple[str, ...]) -> bytes | None:
    if cache is None or not cache.is_absolute():
        return None
    fingerprints = []
    for ecosystem in sorted({LOCKS[Path(path).name] for path in paths}):
        db = cache / "osv-scalibr" / ecosystem / "all.zip"
        if not db.is_file() or db.stat().st_size > 512 * 1024 * 1024:
            return None
        with db.open("rb") as source:
            fingerprints.append(f"{ecosystem}:{file_digest(source, 'sha256').hexdigest()}")
    return ("\n".join(fingerprints)).encode("ascii")


def scan_tool(
    tool: str, scratch: Path, sources: dict[str, bytes], advisory_cache: Path | None,
) -> Receipt:
    root = scratch / tool
    root.mkdir()
    staged = _stage(root, tool, sources)
    paths = tuple(sorted(staged.values()))
    base = (tool, None, None, paths, len(sources) - len(paths))
    if not paths:
        return Receipt(*base, "NOT_RUN", "No supported files in this snapshot.")
    binary = shutil.which(tool)
    if binary is None:
        return Receipt(*base, "UNAVAILABLE", "Scanner executable is unavailable.")
    env = {
        "PATH": os.defpath,
        "HOME": str(root),
        "XDG_CONFIG_HOME": str(root),
        "XDG_CACHE_HOME": str(root),
        "SEMGREP_SETTINGS_FILE": str(root / "semgrep-settings.yml"),
        "SEMGREP_SEND_METRICS": "off",
        "SEMGREP_ENABLE_VERSION_CHECK": "0",
        "LC_ALL": "C",
    }
    try:
        version_command = "version" if tool == "gitleaks" else "--version"
        finished, raw_version = process([binary, version_command], root, env, timeout=8)
        match = VERSION.search(raw_version.decode("ascii", errors="replace"))
        if finished or match is None:
            return Receipt(*base, "INCOMPLETE", "Scanner version did not verify.")
        base = (tool, match[1], None, paths, len(sources) - len(paths))
        report = root / "redacted-gitleaks.json"
        if tool == "gitleaks":
            cfg = RULES / "gitleaks.toml"
            config = cfg.read_bytes()
            tomllib.loads(config.decode("utf-8"))
            args = [
                "dir", "--config", str(cfg), "--redact=100", "--max-target-megabytes=3",
                "--report-format=json", f"--report-path={report}", ".",
            ]
        elif tool == "semgrep":
            cfg = RULES / "semgrep.yml"
            config = cfg.read_bytes()
            args = [
                "scan", "--disable-version-check", "--metrics=off", "--no-rewrite-rule-ids",
                "--no-git-ignore", "--strict", "--max-target-bytes=2097152", "--json",
                "--config", str(cfg), *staged.keys(),
            ]
        else:
            config = _advisories(advisory_cache, paths)
            if config is None:
                return Receipt(*base, "INCOMPLETE", "Offline advisory data is unavailable.")
            env["OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"] = str(advisory_cache)
            args = [
                "scan", "source", "--offline", "--no-resolve", "--all-packages", "--format=json",
            ]
            if any(Path(path).name == "go.mod" for path in paths):
                # Only manifests are admitted here. Do not invoke Go source call analysis.
                args.append("--no-call-analysis=go")
            args.extend(
                f"--sbom={path}" if Path(path).name == "cpp-dependencies.spdx.json"
                else f"--lockfile={path}" for path in staged
            )
        base = (tool, match[1], sha256(config).hexdigest(), paths, len(sources) - len(paths))
        code, raw = process([binary, *args], root, env)
        if tool == "gitleaks":
            if not report.is_file() or report.stat().st_size > MAX_REPORT:
                raise OutputError
            raw = report.read_bytes()
        if code not in ((0,) if tool == "semgrep" else (0, 1)):
            raise OutputError
        parsed = _parsed(tool, root, staged, json.loads(raw))
        if tool != "semgrep" and (code == 1) != bool(parsed):
            raise OutputError
        if tool == "osv-scanner" and _advisories(advisory_cache, paths) != config:
            raise OutputError
        return Receipt(*base, "COMPLETED", None, parsed)
    except TimeoutExpired:
        return Receipt(*base, "INCOMPLETE", "Scanner timed out.")
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return Receipt(
            *base, "INCOMPLETE", "Scanner output or configuration could not be verified.",
        )
