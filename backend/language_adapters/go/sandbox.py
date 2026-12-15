"""Sealed offline Go profile and CIR evidence from real sandbox measurements."""

import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from backend.core.schemas.models import ContractBundle
from backend.core.schemas.validation import canonical_sha256, metric_comparison_key, validate_bundle
from backend.language_adapters.capabilities import CapabilityState, capability_records
from backend.language_adapters.python.records import proof, provenance
from backend.language_adapters.router import Component

from .adapter import PROFILE, SDK, GoRecords, module_prefix

PROFILE_DIR = Path(__file__).resolve().parent / "toolchain"
MODULE = "example.org/genesis/f14go"
_SOURCE = re.compile(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_]+\.go", re.ASCII)
_COVER = re.compile(r"([^:]+):(\d+)\.(\d+),(\d+)\.(\d+) (\d+) (\d+)")
_SHA = re.compile(r"[a-f0-9]{64}")
_FAILURES = {
    "GO_OFFLINE_MODULE_UNAVAILABLE",
    "GO_SDK_UNAVAILABLE",
    "GO_MODULE_NETWORK_REQUIRED",
    "GO_SDK_OR_MODULE_INPUT_UNAVAILABLE",
    "GO_TOOL_OUTPUT_UNVERIFIED",
    "GO_SANDBOX_STORAGE_LIMIT",
    "GO_TEST_BUILD_UNVERIFIED",
}


class GoUnavailable(ValueError):
    """The component cannot enter the sealed, network-disabled profile."""


@dataclass(frozen=True)
class GoPlan:
    component: Component
    files: dict[str, bytes]
    sources: dict[str, str]
    module_sha256: str
    lock_sha256: str
    config_sha256: str

    def command(self, operation):
        return ("/usr/local/bin/python", "-IB", "/opt/genesis/go-profile/run.py", operation)


def plan_go(component, files, frozen):
    prefix = module_prefix(component.root)
    if component.language != "GO":
        raise GoUnavailable("GO_COMPONENT_UNVERIFIED")
    module, lock = (files.get(prefix + name) for name in ("go.mod", "go.sum"))
    if module is None or lock is None:
        raise GoUnavailable("GO_MODULE_OR_LOCK_MISSING")
    if (module, lock) != tuple((PROFILE_DIR / name).read_bytes() for name in ("go.mod", "go.sum")):
        raise GoUnavailable("GO_MODULE_NETWORK_REQUIRED")
    staged = {"go.mod": module, "go.sum": lock}
    sources, tests = {}, set()
    for path in component.paths:
        relative = path.removeprefix(prefix)
        if not path.startswith(prefix) or not _SOURCE.fullmatch(relative) or path not in files:
            raise GoUnavailable("GO_SOURCE_SCOPE_UNVERIFIED")
        staged[relative] = files[path]
        if relative.endswith("_test.go"):
            tests.add(path)
        else:
            sources[relative] = path
    if not sources or not tests or tests != frozen.keys():
        raise GoUnavailable("GO_FROZEN_TEST_SCOPE_UNVERIFIED")
    settings = {
        "runner": sha256((PROFILE_DIR / "run.py").read_bytes()).hexdigest(),
        "profile": PROFILE,
        "sdk": SDK,
        "proxy": "off",
        "workspace": "off",
        "coverage": "count",
    }
    return GoPlan(
        component,
        staged,
        sources,
        sha256(module).hexdigest(),
        sha256(lock).hexdigest(),
        canonical_sha256(settings),
    )


def _tests(report, suite, code):
    expected = set(suite.case_ids)
    started, outcomes, packages, test_packages = set(), {}, {}, set()
    for event, package, name in report["events"]:
        if not isinstance(package, str) or not (
            package == MODULE or package.startswith(MODULE + "/")
        ):
            raise ValueError("unexpected Go test package")
        if name is None:
            if event in {"pass", "fail", "skip"}:
                if package in packages:
                    raise ValueError("duplicate Go package outcome")
                packages[package] = event
            continue
        test_packages.add(package)
        case = "case:" + sha256(f"{package}/{name}".encode()).hexdigest()
        if not isinstance(name, str) or case not in expected:
            raise ValueError("unexpected Go test case")
        if event == "run" and case not in started:
            started.add(case)
        elif event in {"pass", "fail", "skip"} and case in started and case not in outcomes:
            outcomes[case] = event
        else:
            raise ValueError("inconsistent Go test events")
    if expected != started or expected != set(outcomes) or not packages:
        raise ValueError("frozen Go suite did not complete")
    if not test_packages <= packages.keys():
        raise ValueError("frozen Go suite has no package outcome")
    count = {
        state: sum(value == state for value in outcomes.values())
        for state in ("pass", "fail", "skip")
    }
    if bool(report["test_exit"]) != bool(code) or bool(count["fail"]) != bool(code):
        raise ValueError("Go test exit and observed outcomes differ")
    if bool(count["fail"]) != ("fail" in packages.values()):
        raise ValueError("Go test and package outcomes differ")
    outcome = "FAILED" if count["fail"] else "UNVERIFIED" if count["skip"] else "PASSED"
    return {
        "outcome": outcome,
        "total": len(expected),
        "passed": count["pass"],
        "failed": count["fail"],
        "skipped": count["skip"],
    }


def _coverage(report, plan):
    header, *rows = report["coverage"].splitlines()
    if header != "mode: count":
        raise ValueError("unexpected Go coverage mode")
    covered = total = 0
    observed = set()
    paths = set()
    for row in rows:
        match = _COVER.fullmatch(row)
        if not match:
            raise ValueError("invalid Go coverage row")
        path = match[1].removeprefix(MODULE + "/")
        if path == match[1] or path not in plan.sources:
            raise ValueError("coverage escaped the admitted source inventory")
        sl, sc, el, ec, statements, hits = map(int, match.groups()[1:])
        source = plan.files[path].split(b"\n")
        if not (
            1 <= sl <= el <= len(source)
            and 1 <= sc <= len(source[sl - 1]) + 1
            and 1 <= ec <= len(source[el - 1]) + 1
            and (sl, sc) < (el, ec)
            and statements >= 0
            and (path, sl, sc, el, ec) not in observed
        ):
            raise ValueError("Go coverage range is invalid")
        observed.add((path, sl, sc, el, ec))
        paths.add(plan.sources[path])
        total += statements
        covered += statements if hits else 0
    if not total:
        raise ValueError("no statement coverage population")
    return {
        "percent": 100 * covered / total,
        "covered": covered,
        "total": total,
        "paths": sorted(paths),
        "mode": "count",
    }


def observe_go(runtime, plan, suite, operation):
    facts = {
        "build": {"status": "UNVERIFIED"},
        "test": {"outcome": "UNVERIFIED"},
        "coverage": {"percent": None},
        "vet": {"status": "UNVERIFIED"},
        "reason": runtime.reason,
        "sdk": None,
        "component_id": plan.component.component_id,
        "module_sha256": plan.module_sha256,
        "lock_sha256": plan.lock_sha256,
        "config_sha256": plan.config_sha256,
        "environment_sha256": runtime.environment_sha256,
        "suite_sha256": suite.sha256,
    }
    if not (
        runtime.environment_sha256
        and runtime.report_status == "COLLECTED"
        and runtime.go_report
        and runtime.container_exit_code in (0, 20)
        and len(runtime.go_report) <= 176 * 1024
    ):
        return facts
    facts["report_sha256"] = sha256(runtime.go_report).hexdigest()
    try:
        report = json.loads(runtime.go_report)
        if report["operation"] != operation:
            return facts
        if report.get("reason") in _FAILURES and runtime.container_exit_code == 20:
            return {**facts, "reason": report["reason"]}
        if report["sdk"] != SDK:
            return {**facts, "reason": "GO_SDK_VERSION_UNVERIFIED"}
        facts["sdk"] = SDK
        if operation == "build":
            status = report["build"]
            if (status, runtime.container_exit_code) not in (("PASSED", 0), ("FAILED", 20)):
                return facts
            if not _SHA.fullmatch(report["build_sha256"]):
                return facts
            facts["build"] = {"status": status, "sha256": report["build_sha256"]}
            vet = report.get("vet", {})
            if (
                vet.get("status") in {"PASSED", "DIAGNOSTICS"}
                and type(vet["count"]) is int
                and vet["count"] >= 0
                and (vet["count"] == 0) == (vet["status"] == "PASSED")
                and _SHA.fullmatch(vet["sha256"])
            ):
                facts["vet"] = {key: vet[key] for key in ("status", "count", "sha256")}
            return {**facts, "reason": None if status == "PASSED" else "GO_BUILD_FAILED"}
        if type(report["test_exit"]) is not int or report["test_exit"] not in (0, 1):
            return facts
        facts["test"] = _tests(report, suite, runtime.container_exit_code)
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        return {**facts, "reason": "GO_TOOL_REPORT_UNVERIFIED"}
    if facts["test"]["skipped"]:
        return {**facts, "reason": "GO_FROZEN_TEST_SKIPPED"}
    try:
        facts["coverage"] = _coverage(report, plan)
    except (KeyError, TypeError, ValueError, AttributeError):
        return {**facts, "reason": "GO_COVERAGE_UNVERIFIED"}
    return {**facts, "reason": "GO_REGRESSION" if facts["test"]["failed"] else None}


@dataclass(frozen=True)
class GoEvidence:
    bundle: ContractBundle
    facts: dict


def collect_go(bundle, plan, suite, operation, command_sha, facts):
    receipt = bundle.records[0]
    base = receipt.model_dump(
        mode="json",
        include={"schema_version", "scope", "recorded_at", "subject_sha256"},
    )

    def identify(kind, *parts):
        return f"{kind}:{canonical_sha256([receipt.id, *parts])}"

    records = GoRecords(base, identify, plan.component.component_id, {}, {})
    config = {
        key: facts[key]
        for key in (
            "component_id",
            "module_sha256",
            "lock_sha256",
            "config_sha256",
            "suite_sha256",
        )
    }
    config["command_sha256"] = command_sha
    states = {
        name: CapabilityState("UNAVAILABLE", facts["reason"] or "No scoped sandbox proof")
        for name in ("build", "test", "coverage", "quality", "safe_patch")
    }
    proofs = {}

    def add_proof(feature, tool_id):
        tool = provenance(tool_id, SDK, config)
        evidence = records.evidence(feature, tool, facts)
        states[feature] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs[feature] = proof(tool, evidence, ("go", SDK))
        return tool, evidence

    if operation == "build" and facts["build"]["status"] != "UNVERIFIED":
        add_proof("build", "go-build")
    if facts["vet"]["status"] != "UNVERIFIED":
        add_proof("quality", "go-vet")
    if "total" in facts["test"]:
        tool, evidence = add_proof("test", "go-test")
        records.add(
            "TestResult",
            records.id("test", "go"),
            suite_id=suite.id,
            suite_sha256=suite.sha256,
            tool=tool,
            environment_sha256=facts["environment_sha256"],
            execution_status="COMPLETED",
            evidence_ids=[evidence],
            reason="GO_FROZEN_TEST_SKIPPED" if facts["test"]["skipped"] else None,
            **facts["test"],
        )
    if facts["coverage"]["percent"] is not None:
        tool, evidence = add_proof("coverage", "go-cover")
        comparison = {
            "tool": tool,
            "rule_set_version": "go-cover-count-statements-v1",
            "rule_set_reason": None,
            "environment_sha256": facts["environment_sha256"],
            "environment_reason": None,
            "test_suite_sha256": suite.sha256,
            "test_suite_state": "KNOWN",
            "measurement_scope_sha256": canonical_sha256(facts["coverage"]["paths"]),
        }
        metric = records.add(
            "Metric",
            records.id("metric", "go_statement_coverage"),
            name="go_statement_coverage",
            unit="PERCENT",
            currency_code=None,
            direction="HIGHER_IS_BETTER",
            population="NONE",
            denominator=None,
            phase=(
                "BASELINE"
                if receipt.subject_sha256 == bundle.scope.baseline_sha256
                else "CANDIDATE"
            ),
            value=facts["coverage"]["percent"],
            measurement="MEASURED",
            reason=None,
            comparison=comparison,
            attempt_ids=[],
            evidence_ids=[evidence],
        )
        metric["comparison_key"] = metric_comparison_key(metric)
    records.entries.extend(
        capability_records(
            record_base=base,
            identifier=identify,
            language="GO",
            component_id=plan.component.component_id,
            adapter_id=plan.component.adapter_id,
            states=states,
            proofs=proofs,
            tool=None,
            toolchain=[],
            evidence_ids=[],
        )
    )
    payload = bundle.model_dump(mode="json")
    payload["records"].extend(records.entries)
    payload["artifacts"].extend(records.artifacts)
    payload["test_suites"].append(suite.model_dump(mode="json"))
    return GoEvidence(validate_bundle(payload), facts)
