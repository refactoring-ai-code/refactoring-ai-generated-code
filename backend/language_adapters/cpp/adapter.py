"""CIR observations from pinned Clang running inside the F06 sandbox."""

import json
import os
from hashlib import sha256
from pathlib import PurePosixPath

from backend.core.schemas.validation import canonical_sha256, metric_comparison_key
from backend.language_adapters.capabilities import CapabilityState, capability_records
from backend.language_adapters.go.adapter import scalar_range
from backend.language_adapters.python.records import DETERMINISTIC, Records, proof, provenance

from .toolchain.compilation import (
    ABI,
    CLANG_VERSION,
    CMAKE_VERSION,
    CPP_SUFFIXES,
    DATABASE,
    HEADER_SUFFIXES,
    PROFILE,
    QUALITY_RULE,
    CompilationUnavailable,
    compilation_units,
    relative_path,
)

METRIC = "cpp_clang_tidy_finding_count"
COMMAND = ("/usr/local/bin/python", "-IB", "/opt/genesis/cpp/run.py")


class CppRecords(Records):
    def id(self, kind, *parts):
        return self.identify(kind, "cpp", self.base["subject_sha256"], self.component_id, *parts)


def command(operation):
    return (*COMMAND, operation)


def component_sources(root, paths, inputs):
    prefix = root + "/" if root else ""
    units = {
        path.removeprefix(prefix) for path in paths
        if path.startswith(prefix) and PurePosixPath(path).suffix in CPP_SUFFIXES
    }
    sources = {}
    for path, raw in inputs.items():
        if not path.startswith(prefix):
            continue
        relative = path.removeprefix(prefix)
        if (
            relative == DATABASE or relative in units
            or PurePosixPath(path).suffix in HEADER_SUFFIXES
        ):
            sources[relative_path(relative)] = raw
    return sources, units


def _observed_tools(report):
    return (
        report["profile"] == PROFILE and report["abi"] == ABI
        and report.get("tools") == {
            "clang": CLANG_VERSION, "clang-tidy": CLANG_VERSION, "cmake": CMAKE_VERSION,
            "ctest": CMAKE_VERSION, "llvm-cov": CLANG_VERSION, "llvm-profdata": CLANG_VERSION,
        }
    )


def run_sources(root, paths, inputs, runtime=None):
    # The host passes only hash-verified bytes and a fixed image entry point.
    from backend.validation.sandbox.docker import DockerSandbox
    from backend.validation.sandbox.service import _encode

    try:
        sources, paths = component_sources(root, paths, inputs)
        units = compilation_units(sources, paths)
    except CompilationUnavailable as error:
        return None, str(error)
    if not units:
        return None, "CPP_TRANSLATION_UNIT_MISSING"
    if len(sources) > 256 or sum(map(len, sources.values())) > 8 * 1024 * 1024:
        return None, "CPP_ANALYSIS_LIMIT"
    runtime = runtime or DockerSandbox(os.environ.get("GENESIS_SANDBOX_IMAGE_ID"))
    sealed = {path: sha256(raw).hexdigest() for path, raw in sources.items()}
    request = _encode(command("analyze"), sources, sealed, collect_cpp_reports=True)
    execution = runtime.execute(request, collect_cpp_reports=True)
    if execution.report_status != "COLLECTED" or not execution.environment_sha256:
        return None, execution.reason
    try:
        report = json.loads(execution.cpp_report)
        if (
            report.get("operation") != "analyze"
            or not _observed_tools(report)
            or execution.container_exit_code != 0
        ):
            return None, report.get("reason") or "CPP_TOOL_OUTPUT_UNVERIFIED"
        expected = {unit.path: unit.flags for unit in units}
        actual = {row["path"]: tuple(row["flags"]) for row in report["files"]}
        if actual != expected or len(report["files"]) != len(expected):
            return None, "CPP_COMPILE_CONTEXT_UNVERIFIED"
        report.update(root=root, environment=execution.environment_sha256,
                      database=sealed[DATABASE])
        return report, None
    except (KeyError, ValueError, TypeError):
        return None, "CPP_TOOL_OUTPUT_UNVERIFIED"


def _named(root, path):
    return f"{root}/{path}" if root else path


def quality_context(report, paths):
    tool = provenance("clang-tidy", CLANG_VERSION, {"profile": PROFILE, "rule": QUALITY_RULE})
    return {
        "tool": tool, "rule_set_version": PROFILE, "rule_set_reason": None,
        "measurement_scope_sha256": canonical_sha256({
            "database": report["database"], "paths": sorted(paths), "abi": ABI,
        }),
        "environment_sha256": report["environment"], "environment_reason": None,
        "test_suite_state": "NOT_APPLICABLE", "test_suite_sha256": None,
    }


def quality_warnings(report, inputs):
    warning_set = set()
    try:
        for row in report["files"]:
            for path, line, column in row["warnings"]:
                if path.startswith("tests/"):
                    continue
                path = _named(report["root"], path)
                data = inputs[path]
                lines = data.splitlines(keepends=True)
                if not 1 <= line <= len(lines) or not 1 <= column <= len(lines[line - 1]):
                    return None
                start = sum(map(len, lines[:line - 1])) + column - 1
                end = start + len(data[start:].decode()[0].encode())
                if not (coordinates := scalar_range(data, (start, end))):
                    return None
                warning_set.add((path, QUALITY_RULE, coordinates))
    except (IndexError, KeyError, TypeError, ValueError):
        return None
    return sorted(warning_set)


def _quality(records, report, paths):
    warnings = quality_warnings(report, records.sources)
    if warnings is None:
        return None
    context = quality_context(report, paths)
    tool = context["tool"]
    evidence = records.id("evidence", "quality")
    locations = []
    for index, (path, rule, coordinates) in enumerate(warnings):
        location = records.location(path, coordinates, ("quality", index))
        locations.append(location["id"])
        records.add(
            "Finding", records.id("finding", rule, index),
            classification="QUALITY_REFACTOR", category="QUALITY", rule_id=rule,
            tool=tool, location_ids=[location["id"]], evidence_ids=[evidence],
            confidence=DETERMINISTIC, status="OPEN",
            eligibility="ELIGIBLE" if location["resolution"] == "RESOLVED" else "UNRESOLVED",
            eligibility_reason=location["reason"],
        )
    records.evidence("quality", tool, warnings, locations=locations)
    metric = records.add(
        "Metric", records.id("metric", METRIC), name=METRIC, phase="BASELINE",
        value=len(warnings), measurement="MEASURED", reason=None, comparison=context,
        currency_code=None, unit="COUNT", direction="LOWER_IS_BETTER", population="NONE",
        denominator=None, attempt_ids=[], evidence_ids=[evidence],
    )
    metric["comparison_key"] = metric_comparison_key(metric)
    return proof(tool, evidence, ("clang-tidy", CLANG_VERSION))


def _graph(records, report, paths):
    tool = provenance("clang-ast", CLANG_VERSION, {"profile": PROFILE, "abi": ABI})
    evidence = records.id("evidence", "graph")
    declared, locations = {}, []
    root = report["root"]
    definitions = {}
    for row in report["files"]:
        for key, relative, start, stop, public in row.get("definitions", ()):
            definitions.setdefault(key, set()).add((relative, start, stop, public))
    for row in report["files"]:
        for key, relative, name, signature, begin, end, dependent in row["symbols"]:
            public = None
            candidates = definitions.get(key, set())
            if len(candidates) == 1:
                relative, begin, end, public = next(iter(candidates))
            path = _named(root, relative)
            if path not in paths or key in declared:
                continue
            identifier = records.id("symbol", key)
            coords = scalar_range(records.sources[path], (begin, end))
            location = records.location(path, coords, ("declaration", key), identifier)
            uncertain = dependent or location["resolution"] != "RESOLVED"
            records.add(
                "Symbol", identifier, language="CPP", name=name[:2000],
                signature=signature[:2000] if signature else None, location_id=location["id"],
                resolution="UNRESOLVED" if uncertain else "RESOLVED",
                reason="dependent template context" if dependent else location["reason"],
                public_api=public, evidence_ids=[evidence],
            )
            locations.append(location["id"])
            declared[key] = identifier, not uncertain

    edges = set()
    for row in report["files"]:
        for owner, target, path, start, end in row["calls"]:
            if owner not in declared or (owner, target, path, start, end) in edges:
                continue
            edges.add((owner, target, path, start, end))
            target_id, resolved = declared.get(target, (None, False))
            records.add(
                "DependencyEdge", records.id("dependency", owner, target, path, start, end),
                from_symbol_id=declared[owner][0], to_symbol_id=target_id if resolved else None,
                relationship="CALL", resolution="RESOLVED" if resolved else "UNRESOLVED",
                reason=None if resolved else "call target is outside the resolved C++ symbol set",
                evidence_ids=[evidence],
            )
    records.evidence(
        "graph", tool, report, locations=locations, symbols=[item[0] for item in declared.values()],
    )
    return proof(tool, evidence, ("clang", CLANG_VERSION))


def analyze_cpp(component, *, base, identify, files, sources):
    records = CppRecords(base, identify, component.component_id, files, sources)
    report, reason = run_sources(component.root, component.paths, sources)
    details = component.as_dict()
    states = {feature: CapabilityState("UNAVAILABLE", reason or "No scoped C++ evidence")
              for feature in ("parse", "symbol", "dependency", "quality")}
    proofs = {}
    file_reports = []
    if report is None:
        details.update(run_status="UNVERIFIED", reason=reason)
    else:
        graph = _graph(records, report, set(component.paths))
        paths = sorted(
            _named(component.root, row["path"]) for row in report["files"]
            if not row["path"].startswith("tests/")
        )
        for feature in ("parse", "symbol", "dependency"):
            states[feature] = CapabilityState(
                "SUPPORTED", confidence=1.0,
                limitations=("Observed translation units use one recorded compilation context.",),
            )
            proofs[feature] = graph
        if quality := _quality(records, report, paths):
            states["quality"] = CapabilityState("SUPPORTED", confidence=1.0)
            proofs["quality"] = quality
        details.update(run_status="COMPLETED", toolchain=report["tools"], abi=report["abi"],
                       compile_database_sha256=report["database"])
        file_reports = [
            {"path": _named(component.root, row["path"]), "status": "PARSED",
             "compile_flags": row["flags"], "includes": row["includes"],
             "uncertainties": row["uncertainties"]}
            for row in report["files"]
        ]
    records.entries.extend(capability_records(
        record_base=base, identifier=identify, language="CPP", component_id=component.component_id,
        adapter_id=component.adapter_id, states=states, proofs=proofs, tool=None, toolchain=[],
        evidence_ids=[],
    ))
    return records.entries, records.artifacts, details, file_reports
