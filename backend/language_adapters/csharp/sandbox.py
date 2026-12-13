"""A locked .NET profile with independently validated build, TRX, and line coverage."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

from backend.core.schemas.models import ContractBundle
from backend.core.schemas.validation import canonical_sha256, metric_comparison_key, validate_bundle
from backend.language_adapters.capabilities import CapabilityState, capability_records
from backend.language_adapters.python.records import proof, provenance
from backend.language_adapters.router import Component

from .adapter import CSharpRecords

TOOLCHAIN = Path(__file__).resolve().parent / "toolchain"
SDK = "10.0.405"
TEST_SDK = "18.0.1"
XUNIT = "2.9.3"
COVERLET = "6.0.4"
_PROJECT = "Fixture.csproj"
_LOCK = "packages.lock.json"
_SOURCE = re.compile(r"(?:src|tests)/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.-]+\.cs", re.ASCII)
_TRX = {"t": "http://microsoft.com/schemas/VisualStudio/TeamTest/2010"}


class CSharpUnavailable(ValueError):
    """The input cannot be evaluated using the audited SDK and exact offline profile."""


@dataclass(frozen=True)
class CSharpPlan:
    component: Component
    project_sha256: str
    lock_sha256: str
    config_sha256: str
    files: dict[str, bytes]
    sources: dict[str, str]

    def command(self, operation):
        return ("/usr/local/bin/python", "-IB", "/opt/genesis/csharp/run.py", operation)


def plan_csharp(component, files, frozen):
    prefix = component.root + "/" if component.root else ""
    if component.language != "CSHARP" or not all(
        path.startswith(prefix) for path in component.paths
    ):
        raise CSharpUnavailable("CSHARP_COMPONENT_UNVERIFIED")
    if prefix + _LOCK not in files:
        raise CSharpUnavailable("NUGET_LOCK_MISSING")
    try:
        project = files[prefix + _PROJECT]
        lock = files[prefix + _LOCK]
        if project != (TOOLCHAIN / _PROJECT).read_bytes():
            raise CSharpUnavailable("DOTNET_PROJECT_PROFILE_UNSUPPORTED")
        if lock != (TOOLCHAIN / _LOCK).read_bytes():
            raise CSharpUnavailable("NUGET_RESTORE_UNAVAILABLE")
    except (OSError, KeyError) as exc:
        raise CSharpUnavailable("DOTNET_PROJECT_PROFILE_UNAVAILABLE") from exc
    staged = {_PROJECT: project, _LOCK: lock}
    sources = {}
    tests = set()
    for path in component.paths:
        relative = path.removeprefix(prefix)
        if not _SOURCE.fullmatch(relative) or path not in files:
            raise CSharpUnavailable("DOTNET_SOURCE_SCOPE_UNVERIFIED")
        staged[relative] = files[path]
        if relative.startswith("tests/"):
            tests.add(path)
        else:
            sources[relative] = path
    if not sources or not tests or tests != frozen.keys():
        raise CSharpUnavailable("DOTNET_FROZEN_TEST_SCOPE_UNVERIFIED")
    config = canonical_sha256(
        {
            name: sha256((TOOLCHAIN / name).read_bytes()).hexdigest()
            for name in ("Offline.Config", "coverage.runsettings", "run.py", "global.json")
        }
    )
    return CSharpPlan(
        component, sha256(project).hexdigest(), sha256(lock).hexdigest(), config, staged, sources
    )


def _xml(encoded):
    data = base64.b64decode(encoded, validate=True)
    if len(data) > 80 * 1024 or b"<!" in data or b"\0" in data:
        raise ValueError("unsupported report encoding or XML declaration")
    return ElementTree.fromstring(data)


def _tests(report, suite, exit_code):
    if type(report.get("test_exit")) is not int or report["test_exit"] not in (0, 1):
        raise ValueError("missing test exit status")
    document = _xml(report["trx"])
    if document.tag != f"{{{_TRX['t']}}}TestRun":
        raise ValueError("unknown TRX schema")
    definitions = {}
    for row in document.findall("t:TestDefinitions/t:UnitTest", _TRX):
        method = row.find("t:TestMethod", _TRX)
        if method is None or row.attrib["id"] in definitions:
            raise ValueError("ambiguous test definition")
        class_name = method.attrib["className"].split(",", 1)[0]
        signature = class_name + "." + method.attrib["name"]
        definitions[row.attrib["id"]] = "case:" + sha256(signature.encode()).hexdigest()
    observed = {}
    permitted = {"Passed", "Failed", "NotExecuted", "Skipped"}
    for row in document.findall("t:Results/t:UnitTestResult", _TRX):
        case_id = definitions[row.attrib["testId"]]
        status = row.attrib["outcome"]
        if case_id in observed or status not in permitted:
            raise ValueError("unexpected TRX result")
        observed[case_id] = status
    if not observed or set(observed) != set(suite.case_ids):
        raise ValueError("missing or unexpected frozen test")
    total = len(observed)
    passed = list(observed.values()).count("Passed")
    failed = list(observed.values()).count("Failed")
    skipped = total - passed - failed
    counters = document.find("t:ResultSummary/t:Counters", _TRX)
    if counters is None or any(
        int(counters.attrib[name]) != value
        for name, value in (
            ("total", total),
            ("passed", passed),
            ("failed", failed),
        )
    ):
        raise ValueError("TRX counters disagree with test evidence")
    if (report["test_exit"], exit_code) != (int(bool(failed)), 20 if failed else 0):
        raise ValueError("tool and guest exit status disagree")
    return {
        "outcome": "FAILED" if failed else "UNVERIFIED" if skipped else "PASSED",
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
    }


class CoverageUnavailable(ValueError):
    """A Cobertura report lacks verifiable production-source measurements."""


def _coverage(report, plan):
    if not report.get("coverage"):
        raise CoverageUnavailable("REPORT_MISSING")
    document = _xml(report["coverage"])
    if document.tag != "coverage":
        raise CoverageUnavailable("SCHEMA_UNSUPPORTED")
    roots = [row.text or "" for row in document.findall("sources/source")]
    lines = {}
    for row in document.findall("packages/package/classes/class"):
        filename = row.attrib["filename"]
        options = {filename.removeprefix("/work/")}
        options.update((root.rstrip("/") + "/" + filename).removeprefix("/work/") for root in roots)
        matches = options & plan.sources.keys()
        if len(matches) != 1:
            if options & plan.files.keys():
                raise CoverageUnavailable("TEST_OR_PROJECT_FILE_IN_COVERAGE")
            if row.get("name") == "AutoGeneratedProgram":
                raise CoverageUnavailable("SDK_TEST_HOST_IN_COVERAGE")
            raise CoverageUnavailable("SOURCE_MAPPING_UNVERIFIED")
        (relative,) = matches
        max_line = plan.files[relative].count(b"\n") + 1
        counts = lines.setdefault(relative, {})
        for item in row.findall("lines/line"):
            line, hits = (int(item.attrib[key]) for key in ("number", "hits"))
            if not 1 <= line <= max_line or hits < 0:
                raise CoverageUnavailable("SOURCE_POSITION_UNVERIFIED")
            counts[line] = max(counts.get(line, 0), hits)
    if lines.keys() != plan.sources.keys() or not all(lines.values()):
        raise CoverageUnavailable("SOURCE_INVENTORY_INCOMPLETE")
    count = sum(len(items) for items in lines.values())
    covered = sum(hits > 0 for items in lines.values() for hits in items.values())
    if (int(document.attrib["lines-valid"]), int(document.attrib["lines-covered"])) != (
        count,
        covered,
    ):
        raise CoverageUnavailable("COUNTERS_UNVERIFIED")
    return {
        "percent": round(100 * covered / count, 6),
        "covered": covered,
        "lines": count,
        "paths": sorted(plan.sources.values()),
    }


def observe_csharp(runtime, plan, suite, operation):
    facts = {
        "build": {"status": "UNVERIFIED"},
        "test": {"outcome": "UNVERIFIED"},
        "coverage": {"percent": None},
        "reason": runtime.reason,
        "component_id": plan.component.component_id,
        "framework": "net10.0",
        "environment_sha256": runtime.environment_sha256,
        "suite_sha256": suite.sha256,
        "project_sha256": plan.project_sha256,
        "lock_sha256": plan.lock_sha256,
        "config_sha256": plan.config_sha256,
    }
    if (
        not runtime.environment_sha256
        or runtime.report_status != "COLLECTED"
        or not runtime.csharp_report
    ):
        return facts
    try:
        facts["report_sha256"] = sha256(runtime.csharp_report).hexdigest()
        report = json.loads(runtime.csharp_report)
        if report["operation"] != operation or runtime.container_exit_code not in (0, 20):
            return facts
        status = report["status"]
        if (
            status in {"DOTNET_SDK_UNAVAILABLE", "NUGET_RESTORE_UNAVAILABLE"}
            and runtime.container_exit_code == 20
        ):
            codes = report.get("restore_codes", [])
            if isinstance(codes, list) and all(
                isinstance(code, str) and re.fullmatch(r"(?:NU|MSB|NETSDK)[0-9]{4}", code)
                for code in codes
            ):
                facts["restore_codes"] = codes
            for name, pattern in (
                ("restore_exceptions", r"(?:System|Microsoft)(?:\.[A-Za-z0-9_]+)+Exception"),
                ("restore_frames", r"(?:System|Microsoft|NuGet)[.][A-Za-z0-9_.+<>`]{1,180}"),
                ("restore_assemblies", r"(?:System|Microsoft|NuGet)[.][A-Za-z0-9_.-]{1,90}"),
                ("restore_diagnostics", r"[A-Z_]{1,40}"),
            ):
                values = report.get(name, [])
                if (
                    isinstance(values, list)
                    and len(values) <= 10
                    and all(
                        isinstance(value, str) and re.fullmatch(pattern, value) for value in values
                    )
                ):
                    facts[name] = values
            return {**facts, "reason": status}
        if report["sdk"] != SDK:
            return facts
        if (
            status == "BUILD_FAILED"
            and report.get("build") == "FAILED"
            and runtime.container_exit_code == 20
        ):
            return {**facts, "build": {"status": "FAILED", "sdk": SDK}, "reason": "BUILD_FAILED"}
        if report.get("build") != "PASSED":
            return facts
        if operation == "build" and status == "BUILD_PASSED" and runtime.container_exit_code == 0:
            return {**facts, "build": {"status": "PASSED", "sdk": SDK}, "reason": None}
        if operation != "test" or status != "TEST_REPORTED":
            return facts
        facts["test"] = _tests(report, suite, runtime.container_exit_code)
        facts["build"] = {"status": "PASSED", "sdk": SDK}
    except (KeyError, TypeError, ValueError, ElementTree.ParseError, RecursionError):
        return {**facts, "reason": "DOTNET_TEST_REPORT_UNVERIFIED"}
    if facts["test"]["skipped"]:
        return {**facts, "reason": "DOTNET_FROZEN_TEST_SKIPPED"}
    try:
        facts["coverage"] = _coverage(report, plan)
    except CoverageUnavailable as error:
        facts["coverage"]["diagnostic"] = str(error)
        return {**facts, "reason": "DOTNET_COVERAGE_UNVERIFIED"}
    except (KeyError, TypeError, ValueError, ElementTree.ParseError):
        return {**facts, "reason": "DOTNET_COVERAGE_UNVERIFIED"}
    return {**facts, "reason": "DOTNET_REGRESSION" if facts["test"]["failed"] else None}


@dataclass(frozen=True)
class CSharpEvidence:
    bundle: ContractBundle
    facts: dict


def collect_csharp(bundle, plan, suite, operation, command_sha, facts):
    base = bundle.records[0].model_dump(
        mode="json",
        include={"schema_version", "scope", "recorded_at", "subject_sha256"},
    )
    component = plan.component
    receipt_id = bundle.records[0].id

    def identify(kind, *parts):
        return f"{kind}:{canonical_sha256([receipt_id, *parts])}"

    records = CSharpRecords(base, identify, component.component_id, {}, {})
    states = {
        name: CapabilityState("UNAVAILABLE", facts["reason"] or "No scoped proof")
        for name in ("build", "test", "coverage", "safe_patch")
    }
    proofs = {}
    config = {
        key: facts[key]
        for key in ("component_id", "framework", "project_sha256", "lock_sha256", "config_sha256")
    }
    config["command_sha256"] = command_sha
    if operation == "build" and facts["build"]["status"] != "UNVERIFIED":
        tool = provenance("dotnet-sdk", SDK, config)
        evidence = records.evidence("build", tool, facts)
        states["build"] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["build"] = proof(tool, evidence, ("dotnet-sdk", SDK))
    if "total" in facts["test"]:
        tool = provenance("xunit", XUNIT, {**config, "test_sdk": TEST_SDK})
        evidence = records.evidence("test", tool, facts)
        records.add(
            "TestResult",
            records.id("test", "xunit"),
            suite_id=suite.id,
            suite_sha256=suite.sha256,
            tool=tool,
            environment_sha256=facts["environment_sha256"],
            execution_status="COMPLETED",
            reason="DOTNET_FROZEN_TEST_SKIPPED" if facts["test"]["skipped"] else None,
            evidence_ids=[evidence],
            **facts["test"],
        )
        states["test"] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["test"] = proof(tool, evidence, ("dotnet-sdk", SDK), ("xunit", XUNIT))
    if facts["coverage"]["percent"] is not None:
        tool = provenance("coverlet.collector", COVERLET, config)
        evidence = records.evidence("coverage", tool, facts)
        comparison = {
            "tool": tool,
            "rule_set_version": "coverlet-cobertura-lines-v1",
            "rule_set_reason": None,
            "measurement_scope_sha256": canonical_sha256(facts["coverage"]["paths"]),
            "environment_sha256": facts["environment_sha256"],
            "environment_reason": None,
            "test_suite_sha256": suite.sha256,
            "test_suite_state": "KNOWN",
        }
        metric = records.add(
            "Metric",
            records.id("metric", "line_coverage"),
            name="business_logic_line_coverage",
            unit="PERCENT",
            currency_code=None,
            phase="BASELINE"
            if base["subject_sha256"] == bundle.scope.baseline_sha256
            else "CANDIDATE",
            value=facts["coverage"]["percent"],
            measurement="MEASURED",
            reason=None,
            comparison=comparison,
            direction="HIGHER_IS_BETTER",
            population="NONE",
            denominator=None,
            attempt_ids=[],
            evidence_ids=[evidence],
        )
        metric["comparison_key"] = metric_comparison_key(metric)
        states["coverage"] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["coverage"] = proof(
            tool, evidence, ("dotnet-sdk", SDK), ("coverlet.collector", COVERLET)
        )
    records.entries.extend(
        capability_records(
            record_base=base,
            identifier=identify,
            language="CSHARP",
            component_id=component.component_id,
            adapter_id=component.adapter_id,
            states=states,
            tool=None,
            toolchain=[],
            evidence_ids=[],
            proofs=proofs,
        )
    )
    payload = bundle.model_dump(mode="json")
    payload["records"].extend(records.entries)
    payload["artifacts"].extend(records.artifacts)
    payload["test_suites"].append(suite.model_dump(mode="json"))
    return CSharpEvidence(validate_bundle(payload), facts)
