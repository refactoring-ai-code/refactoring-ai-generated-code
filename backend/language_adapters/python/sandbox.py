"""Execute the Python tools only through the authorized Linux Docker worker."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

from backend.core.schemas.models import ContractBundle, TestSuite
from backend.core.schemas.validation import canonical_sha256, metric_comparison_key, validate_bundle
from backend.language_adapters.capabilities import CapabilityState, capability_records
from backend.language_adapters.router import Component

from .records import Records, proof, provenance

if TYPE_CHECKING:
    from backend.validation.sandbox.docker import RuntimeResult

PYTEST_VERSION = "9.2.0"
COVERAGE_VERSION = "7.18.0"
_RESULT_DIR = ".genesis-python-results"
_PYTEST_ARGS = ("-c", "/opt/genesis/pytest.ini", "--rootdir=/work", "--noconftest",
                "--import-mode=importlib", "-p", "no:cacheprovider")

# This program runs under the existing sandbox PID 1, not in the API or worker process.
# Report only test IDs and outcomes. Keep pytest failure text in the isolated process.
_WORKLOAD = """\
import json
import os
import sys
from contextlib import nullcontext
from glob import escape
from hashlib import sha256
from pathlib import Path

import pytest

os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"

try:
    import coverage
    from coverage.exceptions import CoverageException
except ImportError:
    coverage = None


class Results:
    def __init__(self):
        self.ids = []
        self.phases = {}

    def pytest_collection_finish(self, session):
        self.ids = [item.nodeid for item in session.items]

    def pytest_runtest_logreport(self, report):
        self.phases.setdefault(report.nodeid, {})[report.when] = report.outcome

    def cases(self):
        for nodeid in self.ids:
            states = self.phases.get(nodeid, {})
            if "failed" in states.values():
                outcome = "FAILED"
            elif "skipped" in states.values():
                outcome = "SKIPPED"
            elif all(states.get(phase) == "passed" for phase in ("setup", "call", "teardown")):
                outcome = "PASSED"
            else:
                outcome = "UNVERIFIED"
            yield ["case:" + sha256(nodeid.encode()).hexdigest(), outcome]


root, tests, sources, args, output = json.loads(sys.argv[1])
output = Path(output)
output.mkdir(mode=0o700)
sys.path.append(root)
observed = Results()
cov = (
    coverage.Coverage(config_file=False, data_file=None, include=[escape(p) for p in sources])
    if coverage is not None and sources else None
)
with cov.collect() if cov is not None else nullcontext():
    status = int(pytest.main([*args, "--", *tests], plugins=[observed]))
(output / "pytest.json").write_text(json.dumps({
    "version": pytest.__version__, "python": ".".join(map(str, sys.version_info[:3])),
    "exit_code": status, "cases": list(observed.cases()),
}), encoding="utf-8")
if cov is not None:
    try:
        cov.json_report(morfs=sources, outfile=str(output / "coverage.json"))
    except CoverageException:
        pass
sys.exit(status)
"""


@dataclass(frozen=True)
class PythonTestPlan:
    component: Component
    test_paths: tuple[str, ...]

    @property
    def coverage_paths(self) -> tuple[str, ...]:
        return tuple(path for path in self.component.paths if path not in self.test_paths)

    def command(self) -> tuple[str, ...]:
        root = f"/work/{self.component.root}"
        config = json.dumps([
            root, [f"/work/{path}" for path in self.test_paths],
            [f"/work/{path}" for path in self.coverage_paths], list(_PYTEST_ARGS),
            f"/work/{_RESULT_DIR}",
        ], ensure_ascii=True, separators=(",", ":"))
        return "/usr/local/bin/python", "-IB", "-c", _WORKLOAD, config


@dataclass(frozen=True)
class PythonEvidence:
    bundle: ContractBundle
    facts: dict


def _tests(raw: bytes, suite: TestSuite, runtime: RuntimeResult) -> tuple[dict, str, str]:
    report = json.loads(raw)
    rc = report["exit_code"]
    if (type(rc) is not int or rc not in (0, 1) or runtime.container_exit_code != (20 if rc else 0)
            or report["version"] != PYTEST_VERSION):
        raise ValueError("pytest result does not match the runtime")
    cases = report["cases"]
    if (not isinstance(cases, list)
            or any(not isinstance(row, list) or len(row) != 2 for row in cases)):
        raise ValueError("invalid pytest case entries")
    keys = [row[0] for row in cases]
    if len(keys) != len(suite.case_ids) or set(keys) != set(suite.case_ids):
        raise ValueError("pytest cases do not match the sealed suite")
    statuses = [row[1] for row in cases]
    if not statuses or any(status not in ("PASSED", "FAILED", "SKIPPED") for status in statuses):
        raise ValueError("pytest did not complete all collected cases")
    passed, failed, skipped = (statuses.count(key) for key in ("PASSED", "FAILED", "SKIPPED"))
    if bool(failed) != bool(rc):
        raise ValueError("pytest exit and observed failure counts disagree")
    outcome = "FAILED" if failed else "UNVERIFIED" if skipped else "PASSED"
    python_version = report["python"]
    if not isinstance(python_version, str) or not python_version.startswith("3.13."):
        raise ValueError("unexpected sandbox Python version")
    return {
        "outcome": outcome, "total": len(keys), "passed": passed,
        "failed": failed, "skipped": skipped,
    }, report["version"], python_version


def _line_numbers(values) -> list[int]:
    if not isinstance(values, list) or any(type(line) is not int or line < 1 for line in values):
        raise ValueError("invalid coverage line numbers")
    return values


def _coverage(raw: bytes, paths: tuple[str, ...]) -> tuple[int, int, str]:
    report = json.loads(raw)
    meta = report["meta"]
    if meta["version"] != COVERAGE_VERSION or meta["branch_coverage"] is not False:
        raise ValueError("coverage.py version or mode mismatch")
    observed = {}
    for name, data in report["files"].items():
        path = name.removeprefix("/work/")
        if path in observed or path not in paths:
            raise ValueError("coverage report file is outside the component")
        summary = data["summary"]
        covered, statements = summary["covered_lines"], summary["num_statements"]
        if (type(covered) is not int or type(statements) is not int
                or not 0 <= covered <= statements):
            raise ValueError("invalid coverage counts")
        line_fields = ("executed_lines", "missing_lines", "excluded_lines")
        executed, missing, excluded = (set(_line_numbers(data[key])) for key in line_fields)
        executable_covered = executed - excluded
        if (len(executable_covered) != covered or len(missing) != statements - covered
                or (missing & (executed | excluded))):
            raise ValueError("coverage line identities and counts disagree")
        observed[path] = covered, statements
    if observed.keys() != set(paths):
        raise ValueError("coverage report omits component files")
    return (
        sum(row[0] for row in observed.values()), sum(row[1] for row in observed.values()),
        meta["version"],
    )


def _identifier(prefix: str, *parts) -> str:
    return f"{prefix}:{canonical_sha256(list(parts))}"


def observe_tests(runtime: RuntimeResult, suite: TestSuite) -> tuple[dict, str, str] | None:
    if (runtime.report_status != "COLLECTED" or runtime.python_reports is None
            or not runtime.environment_sha256 or runtime.status not in ("COMPLETED", "FAILED")):
        return None
    try:
        return _tests(runtime.python_reports.pytest, suite, runtime)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def collect_test_evidence(
    bundle: ContractBundle, runtime: RuntimeResult, plan: PythonTestPlan, suite: TestSuite,
    command_hash: str, observation: tuple[dict, str, str] | None,
) -> PythonEvidence:
    """Attach independently validated pytest and coverage.py records to the sandbox receipt."""
    seed = bundle.records[0]
    base = seed.model_dump(mode="json", include={"schema_version", "scope", "recorded_at",
                                                 "subject_sha256"})
    component = plan.component
    recorder = Records(base, _identifier, component.component_id, {}, {})
    states = {
        capability: CapabilityState("UNAVAILABLE", "not measured in this sandbox execution")
        for capability in ("parse", "symbol", "dependency", "quality", "build", "security")
    }
    states["safe_patch"] = CapabilityState(
        "NOT_IMPLEMENTED", "Python patch validation is unavailable",
    )
    test_state = CapabilityState("UNAVAILABLE", "pytest proof is missing or invalid")
    coverage_state = CapabilityState("UNAVAILABLE", "coverage.py proof is missing or invalid")
    proofs = {}
    facts = {"test": {"outcome": "UNVERIFIED"}, "coverage": {"percent": None}, "report_sha256": {}}
    reports = runtime.python_reports
    if observation is not None and reports is not None:
        test_facts, pytest_version, python_version = observation
        test_tool = provenance("pytest", pytest_version, {
            "arguments": list(_PYTEST_ARGS), "command_sha256": command_hash,
            "test_paths": list(plan.test_paths),
        })
        test_id = recorder.evidence("pytest", test_tool, reports.pytest)
        recorder.add(
            "TestResult", recorder.id("test", "pytest"), suite_id=suite.id,
            suite_sha256=suite.sha256, tool=test_tool,
            environment_sha256=runtime.environment_sha256, execution_status="COMPLETED",
            reason=None, evidence_ids=[test_id], **test_facts,
        )
        test_state = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["test"] = proof(test_tool, test_id, ("python", python_version),
                               ("pytest", pytest_version))
        facts["test"] = test_facts
        facts["report_sha256"]["pytest"] = sha256(reports.pytest).hexdigest()

        if reports.coverage is not None and plan.coverage_paths:
            try:
                covered, statements, coverage_version = _coverage(
                    reports.coverage, plan.coverage_paths,
                )
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                pass
            else:
                if statements:
                    coverage_state, coverage_proof = _coverage_records(
                        recorder, reports.coverage, plan, suite, runtime,
                        covered, statements, coverage_version, python_version,
                    )
                    proofs["coverage"] = coverage_proof
                    facts["coverage"] = {"covered": covered, "statements": statements,
                                         "percent": round(100 * covered / statements, 6)}
                    facts["report_sha256"]["coverage.py"] = sha256(reports.coverage).hexdigest()
                else:
                    coverage_state = CapabilityState(
                        "UNAVAILABLE", "coverage.py found no executable statements",
                    )
    states.update(test=test_state, coverage=coverage_state)
    recorder.entries.extend(capability_records(
        record_base=base, identifier=_identifier, language="PYTHON",
        component_id=component.component_id, adapter_id=component.adapter_id,
        states=states, tool=None, toolchain=[], evidence_ids=[], proofs=proofs,
    ))
    payload = bundle.model_dump(mode="json")
    payload["records"].extend(recorder.entries)
    payload["artifacts"].extend(recorder.artifacts)
    payload["test_suites"].append(suite.model_dump(mode="json"))
    return PythonEvidence(validate_bundle(payload), facts)


def _coverage_records(
    recorder, raw, plan, suite, runtime, covered, statements, version, python_version,
):
    tool = provenance("coverage.py", version, {"branch": False, "config_file": False, "version": 1})
    evidence_id = recorder.evidence("coverage", tool, raw)
    comparison = {
        "tool": tool, "rule_set_version": "python-line-v1", "rule_set_reason": None,
        "measurement_scope_sha256": canonical_sha256(list(plan.coverage_paths)),
        "environment_sha256": runtime.environment_sha256, "environment_reason": None,
        "test_suite_sha256": suite.sha256, "test_suite_state": "KNOWN",
    }
    metric = recorder.add(
        "Metric", recorder.id("metric", "python_line_coverage"), name="python_line_coverage",
        unit="PERCENT", currency_code=None,
        phase=("BASELINE" if recorder.base["subject_sha256"]
               == recorder.base["scope"]["baseline_sha256"] else "CANDIDATE"),
        value=round(100 * covered / statements, 6), measurement="MEASURED", reason=None,
        comparison=comparison, direction="HIGHER_IS_BETTER", population="NONE", denominator=None,
        attempt_ids=[], evidence_ids=[evidence_id],
    )
    metric["comparison_key"] = metric_comparison_key(metric)
    return CapabilityState("SUPPORTED", confidence=1.0), proof(
        tool, evidence_id, ("python", python_version), ("coverage.py", version),
    )
