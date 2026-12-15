"""Sealed CMake/CTest profile and measured native coverage."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from backend.core.schemas.models import ContractBundle
from backend.core.schemas.validation import canonical_sha256, metric_comparison_key, validate_bundle
from backend.language_adapters.capabilities import CapabilityState, capability_records
from backend.language_adapters.python.records import proof, provenance
from backend.language_adapters.router import Component

from .adapter import CppRecords, _observed_tools, command, component_sources
from .toolchain.compilation import (
    ABI,
    CLANG_VERSION,
    CMAKE_VERSION,
    DATABASE,
    PROFILE,
    CompilationUnavailable,
    compilation_units,
)

PROFILE_DIR = Path(__file__).resolve().parent / "toolchain"
BUILD_FILE = "CMakeLists.txt"
LOCK_FILE = "cpp-dependencies.spdx.json"
TEST_FILES = {"tests/test_main.cpp"}


class CppUnavailable(ValueError):
    """The snapshot cannot enter the admitted CMake profile."""


@dataclass(frozen=True)
class CppPlan:
    component: Component
    files: dict[str, bytes]
    sources: dict[str, str]
    flags: dict
    project_sha256: str
    lock_sha256: str
    config_sha256: str

    def command(self, operation):
        return command(operation)


def plan_cpp(component, inputs, frozen):
    if component.language != "CPP":
        raise CppUnavailable("CPP_COMPONENT_UNVERIFIED")
    prefix = f"{component.root}/" if component.root else ""
    if frozen.keys() != {prefix + name for name in TEST_FILES}:
        raise CppUnavailable("CPP_FROZEN_TEST_SCOPE_UNVERIFIED")
    try:
        files, paths = component_sources(component.root, component.paths, inputs)
        units = compilation_units(files, paths)
        project, lock = (inputs[prefix + name] for name in (BUILD_FILE, LOCK_FILE))
    except CompilationUnavailable as error:
        raise CppUnavailable(str(error)) from error
    except KeyError as error:
        raise CppUnavailable("CPP_BUILD_OR_DEPENDENCY_CONTEXT_MISSING") from error
    sealed = tuple((PROFILE_DIR / name).read_bytes() for name in (BUILD_FILE, LOCK_FILE))
    if (project, lock) != sealed:
        raise CppUnavailable("CPP_CMAKE_OR_DEPENDENCY_PROFILE_UNVERIFIED")
    sources = {path: prefix + path for path in paths if path.startswith("src/")}
    expected_sources = {"src/normalize.cpp", "src/scale.cpp"}
    if sources.keys() != expected_sources or paths != expected_sources | TEST_FILES:
        raise CppUnavailable("CPP_SOURCE_SCOPE_UNVERIFIED")
    flags = {unit.path: list(unit.flags) for unit in units}
    config = {
        "profile": PROFILE, "abi": ABI, "flags": flags,
        "database": sha256(files[DATABASE]).hexdigest(),
        "runner": sha256((PROFILE_DIR / "run.py").read_bytes()).hexdigest(),
        "coverage": "llvm-source-line",
    }
    return CppPlan(
        component, {**files, BUILD_FILE: project, LOCK_FILE: lock}, sources, flags,
        sha256(project).hexdigest(), sha256(lock).hexdigest(), canonical_sha256(config),
    )


def _test_results(report, suite, runtime_exit):
    cases = report["cases"]
    labels = {"case:" + sha256(name.encode()).hexdigest(): status for name, status in cases}
    if (
        not labels or len(labels) != len(cases) or labels.keys() != set(suite.case_ids)
        or any(status not in {"pass", "fail", "skip"} for status in labels.values())
    ):
        raise ValueError("CPP_CTEST_CASE_SCOPE_UNVERIFIED")
    counts = {
        "total": len(labels), "passed": list(labels.values()).count("pass"),
        "failed": list(labels.values()).count("fail"),
        "skipped": list(labels.values()).count("skip"),
    }
    exited_nonzero = bool(runtime_exit)
    if exited_nonzero != bool(report["ctest_exit"]) or exited_nonzero != bool(counts["failed"]):
        raise ValueError("CPP_CTEST_EXIT_UNVERIFIED")
    outcome = "FAILED" if counts["failed"] else "UNVERIFIED" if counts["skipped"] else "PASSED"
    return {**counts, "outcome": outcome}


def _coverage(report, plan):
    rows = report["coverage"]
    if rows.keys() != plan.sources.keys():
        raise ValueError("CPP_COVERAGE_SCOPE_UNVERIFIED")
    covered = total = 0
    for path, row in rows.items():
        hits, lines = row["covered"], row["count"]
        if type(hits) is not int or type(lines) is not int or not (
            0 <= hits <= lines <= len(plan.files[path].splitlines())
        ):
            raise ValueError("CPP_COVERAGE_VALUES_UNVERIFIED")
        covered += hits
        total += lines
    if not total:
        raise ValueError("CPP_COVERAGE_POPULATION_EMPTY")
    return {"percent": 100 * covered / total, "paths": sorted(plan.sources.values()),
            "mode": "llvm-source-line", "covered": covered, "total": total}


def observe_cpp(runtime, plan, suite, operation):
    facts = {
        "build": {"status": "UNVERIFIED"}, "test": {"outcome": "UNVERIFIED"},
        "coverage": {"percent": None}, "reason": runtime.reason,
        "component_id": plan.component.component_id, "project_sha256": plan.project_sha256,
        "lock_sha256": plan.lock_sha256, "config_sha256": plan.config_sha256,
        "environment_sha256": runtime.environment_sha256, "suite_sha256": suite.sha256,
        "tools": None, "abi": ABI, "profile": PROFILE, "compile_flags": plan.flags,
    }
    if not (
        runtime.environment_sha256 and runtime.report_status == "COLLECTED"
        and runtime.cpp_report and runtime.container_exit_code in (0, 20)
    ):
        return facts
    try:
        report = json.loads(runtime.cpp_report)
        if (
            not _observed_tools(report) or report["operation"] != operation
            or report.get("compile_flags") != plan.flags
        ):
            return {**facts, "reason": report.get("reason") or "CPP_TOOL_CONTEXT_UNVERIFIED"}
        if "build" not in report and report.get("reason"):
            return {**facts, "reason": report["reason"], "tools": report["tools"]}
        build = report["build"]
        if build not in {"PASSED", "FAILED", "UNVERIFIED"}:
            raise ValueError("CPP_BUILD_OUTCOME_UNVERIFIED")
        facts.update(build={"status": build}, tools=report["tools"], reason=report.get("reason"))
        if build != "PASSED" or operation == "build":
            if (build == "PASSED") != (runtime.container_exit_code == 0):
                raise ValueError("CPP_BUILD_EXIT_UNVERIFIED")
            return facts
        facts["test"] = _test_results(report, suite, runtime.container_exit_code)
        if facts["test"]["skipped"]:
            return {**facts, "reason": "CPP_FROZEN_TEST_SKIPPED"}
        try:
            facts["coverage"] = _coverage(report, plan)
        except (KeyError, TypeError, ValueError, AttributeError):
            return {**facts, "reason": "CPP_COVERAGE_UNVERIFIED"}
        return {**facts, "reason": "CPP_REGRESSION" if facts["test"]["failed"] else None}
    except (KeyError, TypeError, ValueError):
        return {**facts, "reason": "CPP_SANDBOX_REPORT_UNVERIFIED"}


@dataclass(frozen=True)
class CppEvidence:
    bundle: ContractBundle
    facts: dict


def collect_cpp(bundle, plan, suite, operation, command_sha, facts):
    receipt = bundle.records[0]
    base = receipt.model_dump(
        mode="json", include={"schema_version", "scope", "recorded_at", "subject_sha256"},
    )

    def identify(kind, *parts):
        return f"{kind}:{canonical_sha256([receipt.id, *parts])}"

    records = CppRecords(base, identify, plan.component.component_id, {}, {})
    config = {
        "command_sha256": command_sha, "config_sha256": plan.config_sha256,
        "project_sha256": plan.project_sha256, "lock_sha256": plan.lock_sha256,
        "suite_sha256": suite.sha256, "abi": ABI,
    }
    states = {name: CapabilityState("UNAVAILABLE", facts["reason"] or "No scoped C++ execution")
              for name in ("build", "test", "coverage", "safe_patch")}
    proofs = {}

    def add_proof(feature, tool_id, version):
        tool = provenance(tool_id, version, config)
        evidence = records.evidence(feature, tool, facts)
        states[feature] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs[feature] = proof(tool, evidence, (tool_id, version))
        return tool, evidence

    if operation == "build" and facts["build"]["status"] != "UNVERIFIED":
        add_proof("build", "cmake", CMAKE_VERSION)
    if "total" in facts["test"]:
        tool, evidence = add_proof("test", "ctest", CMAKE_VERSION)
        records.add(
            "TestResult", records.id("test", "cpp"), suite_id=suite.id, suite_sha256=suite.sha256,
            tool=tool, environment_sha256=facts["environment_sha256"], execution_status="COMPLETED",
            evidence_ids=[evidence],
            reason="CPP_FROZEN_TEST_SKIPPED" if facts["test"]["skipped"] else None,
            **facts["test"],
        )
    if facts["coverage"]["percent"] is not None:
        tool, evidence = add_proof("coverage", "llvm-cov", CLANG_VERSION)
        comparison = {
            "tool": tool, "rule_set_version": PROFILE, "rule_set_reason": None,
            "environment_sha256": facts["environment_sha256"], "environment_reason": None,
            "test_suite_sha256": suite.sha256, "test_suite_state": "KNOWN",
            "measurement_scope_sha256": canonical_sha256(facts["coverage"]["paths"]),
        }
        metric = records.add(
            "Metric", records.id("metric", "cpp_line_coverage"), name="cpp_line_coverage",
            unit="PERCENT", currency_code=None, direction="HIGHER_IS_BETTER", population="NONE",
            denominator=None,
            phase=(
                "BASELINE" if receipt.subject_sha256 == bundle.scope.baseline_sha256
                else "CANDIDATE"
            ),
            value=facts["coverage"]["percent"], measurement="MEASURED",
            reason=None, comparison=comparison, attempt_ids=[], evidence_ids=[evidence],
        )
        metric["comparison_key"] = metric_comparison_key(metric)
    records.entries.extend(capability_records(
        record_base=base, identifier=identify, language="CPP",
        component_id=plan.component.component_id,
        adapter_id=plan.component.adapter_id, states=states, proofs=proofs, tool=None, toolchain=[],
        evidence_ids=[],
    ))
    payload = bundle.model_dump(mode="json")
    payload["records"].extend(records.entries)
    payload["artifacts"].extend(records.artifacts)
    payload["test_suites"].append(suite.model_dump(mode="json"))
    return CppEvidence(validate_bundle(payload), facts)
