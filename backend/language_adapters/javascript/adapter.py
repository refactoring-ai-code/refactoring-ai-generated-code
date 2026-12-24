"""Inspect verified JS/TS sources with a pinned, non-executing Node toolchain."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from backend.core.schemas.validation import canonical_sha256, metric_comparison_key
from backend.language_adapters.capabilities import CapabilityState, capability_records, ratio
from backend.language_adapters.python.records import DETERMINISTIC
from backend.language_adapters.router import Component

from .records import Records, proof, provenance

_TOOLCHAIN = Path(__file__).with_name("toolchain")
_RULESET = "genesis-ecmascript-eslint-v1"
_LIMIT = 4 * 1024 * 1024


def _run(inputs: list[dict]) -> dict:
    node = shutil.which("node")
    if node is None:
        raise FileNotFoundError("Node.js is unavailable")
    raw = json.dumps(inputs, ensure_ascii=True).encode("ascii")
    if len(raw) > _LIMIT:
        raise ValueError("static analysis scope exceeds the tool input limit")
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
    result = subprocess.run(
        [node, "--max-old-space-size=192", str(_TOOLCHAIN / "static.cjs")],
        input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd=_TOOLCHAIN, env=env, timeout=25, check=False,
    )
    if result.returncode or not result.stdout or len(result.stdout) > _LIMIT:
        raise ValueError("invalid static tool receipt")
    data = json.loads(result.stdout)
    lock = json.loads((_TOOLCHAIN / "package-lock.json").read_bytes())["packages"]
    for key, name in (
        ("typescript", "typescript"), ("eslint", "eslint"),
        ("typescript_parser", "@typescript-eslint/parser"),
    ):
        if data[key] != lock[f"node_modules/{name}"]["version"]:
            raise ValueError("tool version differs from the repository lockfile")
    if [item["path"] for item in data["reports"]] != [item["name"] for item in inputs]:
        raise ValueError("source scope differs from the request")
    return data


def _symbol(records, path, key, name, span, evidence_id, signature=None, public=None):
    identifier = records.id("symbol", path, *key)
    location = records.location(path, span, ("symbol", path, *key), identifier)
    records.add(
        "Symbol", identifier, language=records.language, name=name, signature=signature,
        location_id=location["id"], resolution=location["resolution"], reason=location["reason"],
        public_api=public, evidence_ids=[evidence_id],
    )
    return identifier, location


def _dependencies(records, reports, tool):
    evidence_id = records.id("evidence", "symbols")
    locations = []
    symbols = []
    modules = {}
    parsed = [item for item in reports if item["status"] == "PARSED"]
    targets = {ref.get("target") for item in parsed for ref in item["imports"]}
    for item in parsed:
        path = item["path"]
        if item["imports"] or path in targets:
            anchor, location = _symbol(
                records, path, ("module",), path, item["module_span"], evidence_id,
            )
            modules[path] = (anchor, location)
            symbols.append(anchor)
            locations.append(location["id"])
        for index, part in enumerate(item["symbols"]):
            symbol, location = _symbol(
                records, path, ("declaration", index), part["name"], part["span"], evidence_id,
                part.get("signature"), part.get("publicApi"),
            )
            symbols.append(symbol)
            locations.append(location["id"])
    resolved = count = 0
    for item in parsed:
        path = item["path"]
        for index, row in enumerate(item["imports"]):
            location = records.location(path, row["span"], ("import", path, index))
            locations.append(location["id"])
            owner, _ = modules[path]
            target, target_location = modules.get(row.get("target"), (None, None))
            confirmed = (
                target_location is not None and target_location["resolution"] == "RESOLVED"
                and location["resolution"] == "RESOLVED"
            )
            records.add(
                "DependencyEdge", records.id("dependency", path, index), from_symbol_id=owner,
                to_symbol_id=target if confirmed else None, relationship="IMPORT",
                resolution="RESOLVED" if confirmed else "UNRESOLVED",
                reason=None if confirmed else row.get("reason", "target range is not verified"),
                evidence_ids=[evidence_id],
            )
            resolved += int(confirmed)
            count += 1
    records.evidence("symbols", tool, reports, locations=locations, symbols=symbols)
    return evidence_id, len(symbols), resolved, count


def _quality(records, data, paths):
    version = data["eslint"]
    tool = provenance("eslint", version, {
        "ruleset": _RULESET, "rules": data["rules"], "typescript_parser": data["typescript_parser"],
        "typescript": data["typescript"], "inline_configuration": False,
    })
    evidence_id = records.id("evidence", "quality")
    findings = []
    for item in data["reports"]:
        path = item["path"]
        for index, entry in enumerate(item["findings"]):
            key = ("eslint", path, index)
            location = records.location(path, entry["span"], key)
            findings.append(location["id"])
            records.add(
                "Finding", records.id("finding", *key), classification="QUALITY_REFACTOR",
                category="QUALITY", rule_id=entry["rule"], tool=tool,
                location_ids=[location["id"]], evidence_ids=[evidence_id], confidence=DETERMINISTIC,
                eligibility="INELIGIBLE",
                eligibility_reason="ECMAScript safe patching is unverified",
                status="OPEN",
            )
    records.evidence("quality", tool, data["reports"], locations=findings)
    comparison = {
        "tool": tool, "rule_set_version": _RULESET, "rule_set_reason": None,
        "measurement_scope_sha256": canonical_sha256({
            "language": records.language, "paths": list(paths), "unit": "finding",
        }),
        "environment_sha256": canonical_sha256({"node": data["node"], "eslint": version}),
        "environment_reason": None, "test_suite_sha256": None, "test_suite_state": "NOT_APPLICABLE",
    }
    metric = records.add(
        "Metric", records.id("metric", "eslint_finding_count"), name="eslint_finding_count",
        unit="COUNT", currency_code=None, phase="BASELINE", value=len(findings),
        measurement="MEASURED", reason=None, comparison=comparison, direction="LOWER_IS_BETTER",
        population="NONE", denominator=None, attempt_ids=[], evidence_ids=[evidence_id],
    )
    metric["comparison_key"] = metric_comparison_key(metric)
    return proof(tool, evidence_id, ("node", data["node"]), ("eslint", version))


def analyze_ecmascript(component: Component, *, base, identify, files, sources):
    records = Records(
        base, identify, component.component_id, files, sources, language=component.language,
    )
    states = {
        name: CapabilityState("UNAVAILABLE", reason) for name, reason in {
            "parse": "the pinned Node compiler did not return a complete observation",
            "symbol": "no file completed source analysis",
            "dependency": "no file completed source analysis",
            "quality": "ESLint did not measure every file in the component",
            "build": "no sandbox build evidence was collected",
            "test": "Vitest was not executed by static analysis",
            "coverage": "no isolated V8 coverage evidence was collected",
        }.items()
    }
    states["safe_patch"] = CapabilityState("NOT_IMPLEMENTED", "ECMAScript patching is unverified")
    inputs = []
    invalid = []
    for path in component.paths:
        try:
            inputs.append({"name": path, "text": sources[path].decode("utf-8")})
        except UnicodeDecodeError:
            invalid.append({"path": path, "status": "INVALID_ENCODING"})
    proofs = {}
    file_reports = invalid
    parsed = 0
    try:
        data = _run(inputs) if inputs else None
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        data = None
    if data:
        reports = data["reports"]
        file_reports = invalid + [
            {key: item[key] for key in ("path", "status", "diagnostics", "quality")}
            for item in reports
        ]
        tool = provenance("typescript-compiler", data["typescript"], {
            "mode": "in-memory-syntax", "language": component.language, "adapter_version": 1,
        })
        tools = (("node", data["node"]), ("typescript", data["typescript"]))
        parse_id = records.evidence("parse", tool, file_reports)
        parsed = sum(row["status"] == "PARSED" for row in reports)
        confidence, reason = ratio(parsed, len(component.paths), "files")
        states["parse"] = CapabilityState(
            "SUPPORTED", confidence=confidence, confidence_reason=reason,
        )
        proofs["parse"] = proof(tool, parse_id, *tools)
        if parsed:
            evidence_id, symbols, resolved, total = _dependencies(records, reports, tool)
            symbol_ratio, symbol_reason = ratio(
                sum(row["resolution"] == "RESOLVED" for row in records.entries
                    if row["kind"] == "Symbol"), symbols, "symbols",
            )
            dep_ratio, dep_reason = ratio(resolved, total, "import edges")
            states["symbol"] = CapabilityState(
                "SUPPORTED", confidence=symbol_ratio, confidence_reason=symbol_reason,
            )
            states["dependency"] = CapabilityState(
                "SUPPORTED", confidence=dep_ratio, confidence_reason=dep_reason,
                limitations=("relative imports in the same language component",),
            )
            proofs["symbol"] = proofs["dependency"] = proof(tool, evidence_id, *tools)
        if not invalid and all(row["quality"] == "MEASURED" for row in reports):
            proofs["quality"] = _quality(records, data, component.paths)
            states["quality"] = CapabilityState("SUPPORTED", confidence=1.0)
    else:
        file_reports = invalid + [
            {"path": item["name"], "status": "UNAVAILABLE"} for item in inputs
        ]
    records.entries.extend(capability_records(
        record_base=base, identifier=identify, language=component.language,
        component_id=component.component_id, adapter_id=component.adapter_id,
        states=states, tool=None, toolchain=[], evidence_ids=[], proofs=proofs,
    ))
    details = component.as_dict()
    details.update(
        run_status="COMPLETED" if data else "UNAVAILABLE", parsed_files=parsed,
        reason=None if data else states["parse"].reason,
    )
    return records.entries, records.artifacts, details, file_reports


def analyze_component(component: Component, **context):
    if component.language != "JAVASCRIPT":
        raise ValueError("JavaScript adapter requires a JavaScript component")
    return analyze_ecmascript(component, **context)
