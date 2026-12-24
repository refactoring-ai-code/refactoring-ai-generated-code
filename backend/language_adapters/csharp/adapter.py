"""Observe scoped C# source with the trusted, in-memory Roslyn helper."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from backend.core.schemas.validation import canonical_sha256, metric_comparison_key
from backend.language_adapters.capabilities import CapabilityState, capability_records, ratio
from backend.language_adapters.coordinates import (
    CoordinateError,
    SourceText,
    utf16_to_scalar_column,
)
from backend.language_adapters.python.records import DETERMINISTIC, Records, proof, provenance

ADAPTER_ID = "adapter:csharp-roslyn"
HELPER_DIR = Path(__file__).resolve().parent / "helper"
HELPER_DLL = HELPER_DIR / "bin/Release/net10.0/Genesis.Roslyn.dll"
PROFILE = "genesis-roslyn-warnings-v1"
DOTNET_RUNTIME = "10.0.16"
STABLE_WARNINGS = {"CS0162", "CS0168", "CS0219"}
MAX_SOURCE_BYTES = 8 * 1024 * 1024


@dataclass
class CSharpRecords(Records):
    def id(self, kind: str, *parts) -> str:
        return self.identify(kind, "csharp", self.base["subject_sha256"], self.component_id, *parts)


def run_sources(sources):
    """Pass only verified text to a provisioned helper; submitted projects are never loaded."""
    dotnet = shutil.which(os.getenv("GENESIS_CSHARP_DOTNET", "dotnet"))
    helper = Path(os.getenv("GENESIS_CSHARP_HELPER_DLL", str(HELPER_DLL))).resolve()
    if dotnet is None:
        return None, "DOTNET_SDK_UNAVAILABLE"
    if not helper.is_file():
        return None, "ROSLYN_HELPER_UNAVAILABLE"
    if sum(map(len, sources.values())) > MAX_SOURCE_BYTES or len(sources) > 256:
        return None, "ROSLYN_INPUT_LIMIT"
    try:
        documents = []
        for path, raw in sorted(sources.items()):
            source = SourceText.decode(raw)
            if any(separator in source.text for separator in ("\x85", "\u2028", "\u2029")):
                raise CoordinateError("Roslyn line separator has no CIR mapping")
            documents.append({"path": path, "text": source.text})
    except CoordinateError:
        return None, "CSHARP_SOURCE_COORDINATES_UNAVAILABLE"
    env = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "TMP", "TEMP", "TMPDIR")
        if key in os.environ
    }
    env.update(
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_GENERATE_ASPNET_CERTIFICATE="false",
        DOTNET_NOLOGO="1",
        DOTNET_ROLL_FORWARD="Disable",
    )
    try:
        result = subprocess.run(
            [dotnet, "--fx-version", DOTNET_RUNTIME, str(helper)],
            input=json.dumps(documents).encode(),
            capture_output=True,
            cwd=HELPER_DIR,
            timeout=30,
            check=False,
            env=env,
        )
        if result.returncode and b"aka.ms/dotnet/app-launch-failed" in result.stderr:
            return None, "DOTNET_SDK_UNAVAILABLE"
        if result.returncode or len(result.stdout) > 16 * 1024 * 1024:
            return None, "ROSLYN_EXECUTION_UNVERIFIED"
        data = json.loads(result.stdout)
        if [row["path"] for row in data["files"]] != sorted(sources):
            return None, "ROSLYN_SOURCE_INVENTORY_MISMATCH"
        return data, None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, RecursionError):
        return None, "ROSLYN_EXECUTION_UNVERIFIED"


def scalar_range(raw, native):
    try:
        text = SourceText.decode(raw)
        sl, sc, el, ec = native
        start = utf16_to_scalar_column(text.line(sl), sc)
        end = utf16_to_scalar_column(text.line(el), ec)
        return (sl, start, el, end) if (el, end) > (sl, start) else None
    except (CoordinateError, TypeError, ValueError):
        return None


def _symbols(records, report, tool):
    evidence = records.id("evidence", "symbols")
    symbols, anchors, locations = {}, {}, []
    for file in report["files"]:
        path = file["path"]
        for declaration in file["declarations"]:
            key = declaration["key"]
            symbol = records.id("symbol", key)
            span = scalar_range(records.sources[path], declaration["range"])
            location = records.location(path, span, ("symbol", key), symbol)
            verified = location["resolution"] == "RESOLVED"
            if verified and declaration.get("callable"):
                extent = scalar_range(records.sources[path], declaration["callable"])
                if extent and extent[:2] <= span[:2] and extent[2:] >= span[2:]:
                    body = records.location(path, extent, ("callable", key), symbol)
                    locations.append(body["id"])
            records.add(
                "Symbol",
                symbol,
                language="CSHARP",
                name=declaration["name"][:2000],
                signature=declaration["signature"][:2000],
                location_id=location["id"],
                resolution=location["resolution"],
                reason=location["reason"],
                public_api=declaration["publicApi"],
                evidence_ids=[evidence],
            )
            symbols[key] = (symbol, verified)
            locations.append(location["id"])
        if any(edge["owner"] not in symbols for edge in file["dependencies"]):
            source = SourceText.decode(records.sources[path])
            end = (len(source.lines), len(source.lines[-1]) + 1)
            symbol = records.id("symbol", "file", path)
            location = records.location(path, (1, 1, *end), ("file", path), symbol)
            records.add(
                "Symbol",
                symbol,
                language="CSHARP",
                name=path,
                signature=None,
                location_id=location["id"],
                resolution=location["resolution"],
                reason=location["reason"],
                public_api=None,
                evidence_ids=[evidence],
            )
            anchors[path] = symbol
            locations.append(location["id"])
    records.evidence(
        "symbols",
        tool,
        report["files"],
        locations=locations,
        symbols=[symbol for symbol, _ in symbols.values()] + list(anchors.values()),
    )
    return symbols, anchors, evidence


def _dependencies(records, report, tool, symbols, anchors):
    evidence = records.id("evidence", "references")
    locations = []
    resolved = 0
    for file in report["files"]:
        path = file["path"]
        for index, edge in enumerate(file["dependencies"]):
            key = (path, index)
            location = records.location(
                path, scalar_range(records.sources[path], edge["range"]), ("reference", *key)
            )
            locations.append(location["id"])
            owner, owner_verified = symbols.get(edge["owner"], (anchors.get(path), True))
            target, target_verified = symbols.get(edge["target"], (None, False))
            verified = owner_verified and target_verified and location["resolution"] == "RESOLVED"
            records.add(
                "DependencyEdge",
                records.id("dependency", *key),
                from_symbol_id=owner,
                to_symbol_id=target if verified else None,
                relationship=edge["relationship"],
                resolution="RESOLVED" if verified else "UNRESOLVED",
                reason=None if verified else (edge["reason"] or "SYMBOL_OR_RANGE_UNVERIFIED"),
                evidence_ids=[evidence],
            )
            resolved += verified
    records.evidence("references", tool, report["files"], locations=locations)
    return resolved, len(locations), evidence


def quality_context(report, paths):
    tool = provenance(
        "roslyn",
        report["roslyn"],
        {
            "language_version": "14.0",
            "framework_metadata": "net10.0-runtime",
            "profile": PROFILE,
            "rules": sorted(STABLE_WARNINGS),
        },
    )
    return {
        "tool": tool,
        "rule_set_version": PROFILE,
        "rule_set_reason": None,
        "measurement_scope_sha256": canonical_sha256(
            {
                "language": "CSHARP",
                "paths": list(paths),
                "definition": "roslyn_warning_count",
            }
        ),
        "environment_sha256": canonical_sha256(
            {"runtime": report["runtime"], "roslyn": report["roslyn"]}
        ),
        "environment_reason": None,
        "test_suite_sha256": None,
        "test_suite_state": "NOT_APPLICABLE",
    }


def quality_warnings(report, sources):
    if report["semanticErrors"]:
        return None
    warnings = [
        (item["path"], item["rule"], scalar_range(sources[item["path"]], item["range"]))
        for item in report["warnings"]
        if item["rule"] in STABLE_WARNINGS
    ]
    return warnings if all(span is not None for _, _, span in warnings) else None


def _quality(records, report, sources, warnings):
    comparison = quality_context(report, sorted(sources))
    tool = comparison["tool"]
    evidence = records.id("evidence", "quality")
    locations = []
    for index, (path, rule, span) in enumerate(warnings):
        key = ("roslyn", path, index)
        location = records.location(path, span, key)
        locations.append(location["id"])
        records.add(
            "Finding",
            records.id("finding", *key),
            classification="QUALITY_REFACTOR",
            category="QUALITY",
            rule_id=rule,
            tool=tool,
            location_ids=[location["id"]],
            evidence_ids=[evidence],
            confidence=DETERMINISTIC,
            eligibility="ELIGIBLE" if location["resolution"] == "RESOLVED" else "UNRESOLVED",
            eligibility_reason=location["reason"],
            status="OPEN",
        )
    records.evidence("quality", tool, report["warnings"], locations=locations)
    metric = records.add(
        "Metric",
        records.id("metric", "roslyn_warning_count"),
        name="roslyn_warning_count",
        unit="COUNT",
        currency_code=None,
        phase="BASELINE",
        value=len(warnings),
        measurement="MEASURED",
        reason=None,
        comparison=comparison,
        direction="LOWER_IS_BETTER",
        population="NONE",
        denominator=None,
        attempt_ids=[],
        evidence_ids=[evidence],
    )
    metric["comparison_key"] = metric_comparison_key(metric)
    return proof(tool, evidence, ("roslyn", report["roslyn"]), ("dotnet", report["runtime"]))


def analyze_csharp(component, *, base, identify, files, sources):
    admitted = {path: sources[path] for path in component.paths}
    records = CSharpRecords(base, identify, component.component_id, files, sources)
    result, reason = run_sources(admitted)
    states = {
        name: CapabilityState("UNAVAILABLE", reason or "Roslyn measurement is incomplete")
        for name in ("parse", "symbol", "dependency", "quality")
    }
    states.update(
        {
            name: CapabilityState("UNAVAILABLE", "No scoped sandbox proof")
            for name in ("build", "test", "coverage", "safe_patch")
        }
    )
    proofs = {}
    file_reports = []
    counts = {}
    if result:
        file_reports = [
            {
                "path": row["path"],
                "status": "SYNTAX_ERROR" if row["syntaxErrors"] else "PARSED",
                "diagnostics": row["syntaxErrors"],
            }
            for row in result["files"]
        ]
        tool = provenance(
            "roslyn", result["roslyn"], {"mode": "in-memory", "language_version": "14.0"}
        )
        tools = (("roslyn", result["roslyn"]), ("dotnet", result["runtime"]))
        parse = records.evidence("parse", tool, file_reports)
        parsed = sum(not row["syntaxErrors"] for row in result["files"])
        confidence, reason_text = ratio(parsed, len(admitted), "files")
        states["parse"] = CapabilityState(
            "SUPPORTED", confidence=confidence, confidence_reason=reason_text
        )
        proofs["parse"] = proof(tool, parse, *tools)
        if parsed:
            symbols, anchors, evidence = _symbols(records, result, tool)
            refs, total, dep_evidence = _dependencies(records, result, tool, symbols, anchors)
            count = sum(resolved for _, resolved in symbols.values())
            counts = {
                "symbols": len(symbols),
                "resolved_symbols": count,
                "references": total,
                "resolved_references": refs,
            }
            for kind, value, size, label, eid in (
                ("symbol", count, len(symbols), "declarations", evidence),
                ("dependency", refs, total, "references", dep_evidence),
            ):
                confidence, reason_text = ratio(value, size, label)
                states[kind] = CapabilityState(
                    "SUPPORTED",
                    confidence=confidence,
                    confidence_reason=reason_text,
                    limitations=("same-component source and runtime framework metadata",),
                )
                proofs[kind] = proof(tool, eid, *tools)
            prefix = component.root + "/" if component.root else ""
            quality_sources = {
                path: raw
                for path, raw in admitted.items()
                if not path.removeprefix(prefix).startswith("tests/")
            }
            quality_result = (
                result
                if quality_sources == admitted
                else (run_sources(quality_sources)[0] if quality_sources else None)
            )
            warnings = quality_warnings(quality_result, quality_sources) if quality_result else None
            if warnings is not None:
                proofs["quality"] = _quality(records, quality_result, quality_sources, warnings)
                states["quality"] = CapabilityState(
                    "SUPPORTED", confidence=1, limitations=("three compiler warning rules",)
                )
    records.entries.extend(
        capability_records(
            record_base=base,
            identifier=identify,
            language="CSHARP",
            component_id=component.component_id,
            adapter_id=ADAPTER_ID,
            states=states,
            tool=None,
            toolchain=[],
            evidence_ids=[],
            proofs=proofs,
        )
    )
    details = {
        **component.as_dict(),
        "run_status": "COMPLETED" if result else "UNAVAILABLE",
        "reason": reason,
        "counts": counts,
    }
    return records.entries, records.artifacts, details, file_reports
