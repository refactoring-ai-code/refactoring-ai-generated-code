"""Module-scoped Go parser/type observations for verified V0 files."""

from __future__ import annotations

import json
import os
import re
import subprocess
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from backend.core.schemas.validation import canonical_sha256, metric_comparison_key
from backend.language_adapters.capabilities import CapabilityState, capability_records, ratio
from backend.language_adapters.python.records import DETERMINISTIC, Records, proof, provenance

SDK = "go1.26.12"
RULE = "go-redundant-bool-comparison"
PROFILE = "genesis-go-linux-amd64-v1"
METRIC = "go_quality_finding_count"
_MODULE = re.compile(rb"(?m)^module[ \t]+([A-Za-z0-9][A-Za-z0-9._/-]*)[ \t]*\r?$")
_LANG = re.compile(rb"(?m)^go[ \t]+([0-9]+\.[0-9]+(?:\.[0-9]+)?)[ \t]*\r?$")


def module_prefix(root):
    return root + "/" if root else ""


def module_inputs(paths, files):
    """Find one owning go.mod, including for an isolated module under a go.work."""
    roots = []
    for path in paths:
        root = next(
            (
                parent
                for parent in PurePosixPath(path).parents
                if ("" if parent == PurePosixPath(".") else f"{parent}/") + "go.mod" in files
            ),
            None,
        )
        roots.append(root)
    if not roots or roots[0] is None or any(root != roots[0] for root in roots):
        return None
    root = "" if roots[0] == PurePosixPath(".") else str(roots[0])
    prefix = module_prefix(root)
    manifest = files[prefix + "go.mod"]
    module, lang = _MODULE.search(manifest), _LANG.search(manifest)
    if module is None or lang is None:
        return None
    workspace = next(
        (
            ("" if parent == PurePosixPath(".") else f"{parent}/") + "go.work"
            for parent in (roots[0], *roots[0].parents)
            if ("" if parent == PurePosixPath(".") else f"{parent}/") + "go.work" in files
        ),
        None,
    )
    lock = files.get(prefix + "go.sum")
    return {
        "root": root,
        "module": module[1].decode(),
        "language": "go" + lang[1].decode(),
        "go_mod": sha256(manifest).hexdigest(),
        "go_sum": sha256(lock).hexdigest() if lock is not None else None,
        "workspace": sha256(files[workspace]).hexdigest() if workspace else None,
    }


def run_sources(sources, module):
    helper = os.environ.get("GENESIS_GO_HELPER")
    root = os.environ.get("GENESIS_GO_ROOT")
    if not helper or not root or not Path(helper).is_absolute() or not Path(root).is_absolute():
        return None, "GO_SDK_OR_ANALYZER_UNAVAILABLE"
    try:
        prefix = module_prefix(module["root"])
        payload = json.dumps(
            {
                "Module": module["module"],
                "Language": module["language"],
                "Files": {
                    path.removeprefix(prefix): raw.decode("utf-8") for path, raw in sources.items()
                },
            },
            ensure_ascii=False,
        ).encode()
        if len(payload) > 4 * 1024 * 1024:
            return None, "GO_ANALYSIS_LIMIT"
        with TemporaryDirectory(prefix="genesis-go-analysis-") as temp:
            env = {
                "GOROOT": root,
                "GOPATH": temp,
                "GOENV": "off",
                "GOTOOLCHAIN": "local",
                "GOPROXY": "off",
                "GOSUMDB": "off",
                "GOWORK": "off",
                "GOVCS": "*:off",
                "GOMAXPROCS": "2",
            }
            if system_root := os.environ.get("SYSTEMROOT"):
                env["SYSTEMROOT"] = system_root
            result = subprocess.run(
                [helper],
                input=payload,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=env,
                cwd=temp,
                timeout=35,
                check=False,
            )
        if result.returncode or len(result.stdout) > 16 * 1024 * 1024:
            return None, "GO_ANALYZER_RUN_UNVERIFIED"
        report = json.loads(result.stdout)
        if report["Version"] != SDK:
            return None, "GO_SDK_VERSION_UNVERIFIED"
        if sorted(prefix + row["Path"] for row in report["Files"]) != sorted(sources):
            return None, "GO_ANALYSIS_SCOPE_UNVERIFIED"
        for row in report["Files"]:
            row["Path"] = prefix + row["Path"]
        report["Module"] = module
        report["HelperSha256"] = sha256(Path(helper).read_bytes()).hexdigest()
        return report, None
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.TimeoutExpired):
        return None, "GO_ANALYZER_RUN_UNVERIFIED"


def scalar_range(raw, span):
    try:
        start, end = span
        if not 0 <= start < end <= len(raw):
            return None
        result = []
        for index in (start, end):
            line_start = raw.rfind(b"\n", 0, index) + 1
            segment = raw[line_start:index]
            if b"\r" in segment:
                return None
            result.extend((raw.count(b"\n", 0, index) + 1, len(segment.decode()) + 1))
        return tuple(result)
    except (TypeError, ValueError):
        return None


class GoRecords(Records):
    def id(self, kind, *parts):
        return self.identify(kind, "go", self.base["subject_sha256"], self.component_id, *parts)


def quality_context(report, paths):
    tool = provenance("go-types", report["Version"], {"profile": PROFILE, "rule": RULE})
    return {
        "tool": tool,
        "rule_set_version": PROFILE,
        "rule_set_reason": None,
        "measurement_scope_sha256": canonical_sha256(
            {
                "paths": sorted(path for path in paths if not path.endswith("_test.go")),
                "module": report["Module"],
                "definition": METRIC,
            },
        ),
        "environment_sha256": canonical_sha256(
            {"sdk": report["Version"], "helper": report["HelperSha256"], "profile": PROFILE},
        ),
        "environment_reason": None,
        "test_suite_sha256": None,
        "test_suite_state": "NOT_APPLICABLE",
    }


def quality_warnings(report, sources):
    production = [row for row in report["Files"] if not row["Path"].endswith("_test.go")]
    if not production or any(row["Reason"] for row in production):
        return None
    warnings = [
        (row["Path"], item["Rule"], scalar_range(sources[row["Path"]], item["Range"]))
        for row in production
        for item in (row["Diagnostics"] or ())
    ]
    return warnings if all(span is not None for _, _, span in warnings) else None


def _quality(records, report, sources, warnings):
    context = quality_context(report, sources)
    tool = context["tool"]
    evidence_id = records.id("evidence", "quality")
    locations = []
    for index, (path, rule, span) in enumerate(warnings):
        location = records.location(path, span, ("quality", index))
        locations.append(location["id"])
        records.add(
            "Finding",
            records.id("finding", rule, index),
            classification="QUALITY_REFACTOR",
            category="QUALITY",
            rule_id=rule,
            tool=tool,
            location_ids=[location["id"]],
            evidence_ids=[evidence_id],
            confidence=DETERMINISTIC,
            status="OPEN",
            eligibility="ELIGIBLE" if location["resolution"] == "RESOLVED" else "UNRESOLVED",
            eligibility_reason=location["reason"],
        )
    records.evidence("quality", tool, report["Files"], locations=locations)
    metric = records.add(
        "Metric",
        records.id("metric", METRIC),
        name=METRIC,
        phase="BASELINE",
        value=len(warnings),
        measurement="MEASURED",
        reason=None,
        comparison=context,
        currency_code=None,
        unit="COUNT",
        direction="LOWER_IS_BETTER",
        population="NONE",
        denominator=None,
        attempt_ids=[],
        evidence_ids=[evidence_id],
    )
    metric["comparison_key"] = metric_comparison_key(metric)
    return proof(tool, evidence_id, ("go", report["Version"]))


def _graph(records, report, tool):
    evidence = records.id("evidence", "graph")
    symbols, locations = {}, []
    for row in report["Files"]:
        path = row["Path"]
        for item in row["Declarations"] or ():
            key = item["Key"]
            identifier = records.id("symbol", key)
            location = records.location(
                path,
                scalar_range(records.sources[path], item["Range"]),
                ("decl", key),
                identifier,
            )
            records.add(
                "Symbol",
                identifier,
                language="GO",
                name=item["Name"][:2000],
                signature=item["Signature"][:2000] or None,
                location_id=location["id"],
                resolution=location["resolution"],
                reason=location["reason"],
                public_api=item["Public"],
                evidence_ids=[evidence],
            )
            symbols[key] = (identifier, location["resolution"] == "RESOLVED")
            locations.append(location["id"])
    seen = resolved = 0
    for row in report["Files"]:
        path = row["Path"]
        for index, edge in enumerate(row["Edges"] or ()):
            key = (path, index)
            location = records.location(
                path,
                scalar_range(records.sources[path], edge["Range"]),
                ("edge", *key),
            )
            locations.append(location["id"])
            owner, owner_ok = symbols[edge["Owner"]]
            target, target_ok = symbols.get(edge["Target"], (None, False))
            verified = owner_ok and target_ok and location["resolution"] == "RESOLVED"
            records.add(
                "DependencyEdge",
                records.id("dependency", *key),
                from_symbol_id=owner,
                to_symbol_id=target if verified else None,
                relationship=edge["Relationship"],
                resolution="RESOLVED" if verified else "UNRESOLVED",
                reason=None if verified else edge["Reason"] or "GO_SYMBOL_OR_RANGE_UNVERIFIED",
                evidence_ids=[evidence],
            )
            seen += 1
            resolved += verified
    records.evidence(
        "graph",
        tool,
        report,
        locations=locations,
        symbols=[symbol for symbol, _ in symbols.values()],
    )
    return seen, resolved, evidence


def analyze_go(component, *, base, identify, files, sources):
    admitted = {path: sources[path] for path in component.paths}
    records = GoRecords(base, identify, component.component_id, files, sources)
    module = module_inputs(admitted, sources)
    report, reason = run_sources(admitted, module) if module else (None, "GO_MODULE_UNVERIFIED")
    states = {
        name: CapabilityState("UNAVAILABLE", reason or "No scoped sandbox proof")
        for name in (
            "parse",
            "symbol",
            "dependency",
            "quality",
            "build",
            "test",
            "coverage",
            "safe_patch",
        )
    }
    proofs, file_reports = {}, []
    details = {**component.as_dict(), "run_status": "NOT_RUN", "reason": reason, "module": module}
    if report:
        tool = provenance("go-parser", report["Version"], {"profile": PROFILE})
        seen, resolved, evidence = _graph(records, report, tool)
        for row in report["Files"]:
            file_reports.append(
                {
                    "path": row["Path"],
                    "status": "PARSED" if row["Declarations"] else "UNVERIFIED",
                    "reason": row["Reason"] or None,
                }
            )
        parsed = sum(row["status"] == "PARSED" for row in file_reports)
        for feature, count, total in (
            ("parse", parsed, len(admitted)),
            ("symbol", parsed, len(admitted)),
            ("dependency", resolved, seen),
        ):
            if parsed:
                confidence, reason_text = ratio(
                    count, total, "files" if feature != "dependency" else "observed references"
                )
                states[feature] = CapabilityState(
                    "SUPPORTED", confidence=confidence, confidence_reason=reason_text
                )
                proofs[feature] = proof(tool, evidence, ("go", report["Version"]))
        warnings = quality_warnings(report, admitted)
        if warnings is not None:
            states["quality"] = CapabilityState("SUPPORTED", confidence=1.0)
            proofs["quality"] = _quality(records, report, admitted, warnings)
        details.update(run_status="COMPLETED", reason=None, resolved=resolved, references=seen)
    records.entries.extend(
        capability_records(
            record_base=base,
            identifier=identify,
            language="GO",
            component_id=component.component_id,
            adapter_id=component.adapter_id,
            states=states,
            tool=None,
            toolchain=[],
            evidence_ids=[],
            proofs=proofs,
        )
    )
    return records.entries, records.artifacts, details, file_reports
