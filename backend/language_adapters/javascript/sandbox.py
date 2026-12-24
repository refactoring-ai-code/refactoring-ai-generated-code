"""Admitted JS/TS plans and independent Vitest, tsc and V8 measurements."""

from __future__ import annotations

import json
import re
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

_REPORT_DIR = ".genesis-jsts-results"
_NODE = "24.22.2"
_VITEST = "5.1.0"
_COVERAGE = "5.1.0"
_TYPESCRIPT = "6.0.3"
_CASE = re.compile(r"case:[0-9a-f]{64}")
_TEST_NAME = re.compile(r"^[\w./-]+\.(?:test|spec)\.[cm]?[jt]sx?$", re.ASCII)
_MANIFEST_POLICY = ("dependencies", "devDependencies", "peerDependencies",
                    "optionalDependencies", "workspaces", "overrides", "imports")


class ComponentUnavailable(ValueError):
    """The package cannot be evaluated in its current locked component scope."""


@dataclass(frozen=True)
class JstsTestPlan:
    component: Component
    tests: tuple[str, ...]
    sources: tuple[str, ...]
    manifest_path: str
    lock_path: str
    lock_sha256: str

    def relative(self, path: str) -> str:
        return path.removeprefix(f"{self.component.root}/") if self.component.root else path

    def command(self) -> tuple[str, ...]:
        root = f"/work/{self.component.root}" if self.component.root else "/work"
        settings = json.dumps({
            "root": root,
            "tests": [self.relative(path) for path in self.tests],
            "sources": [self.relative(path) for path in self.sources],
            "output": f"/work/{_REPORT_DIR}",
            "language": self.component.language,
        }, ensure_ascii=True, separators=(",", ":"))
        return (
            "/opt/genesis/jsts-node", "--max-old-space-size=128",
            "/opt/genesis/jsts/sandbox.mjs", settings,
        )


def plan_tests(
    component: Component, files: dict[str, bytes], frozen: dict[str, str],
) -> JstsTestPlan:
    prefix = f"{component.root}/" if component.root else ""
    manifest, lock = prefix + "package.json", prefix + "package-lock.json"
    tests = tuple(sorted(frozen))
    if (
        not tests or not set(tests) <= set(component.paths)
        or not all(_TEST_NAME.fullmatch(name) for name in tests)
        or any(not name.startswith(prefix) for name in component.paths)
        or any(path.split("/", 1)[0] == _REPORT_DIR for path in files)
    ):
        raise ComponentUnavailable("JSTS_TEST_SCOPE_UNVERIFIED")
    sources = tuple(
        name for name in component.paths if name not in frozen and not _TEST_NAME.fullmatch(name)
    )
    if set(component.paths) != set(tests) | set(sources):
        raise ComponentUnavailable("JSTS_TEST_SCOPE_UNVERIFIED")
    if manifest not in files or lock not in files:
        raise ComponentUnavailable("JSTS_PACKAGE_LOCK_MISSING")
    try:
        package, locked = (json.loads(files[name]) for name in (manifest, lock))
        locked_root = locked["packages"][""]
        if not (
            isinstance(package, dict) and isinstance(locked_root, dict)
            and locked["lockfileVersion"] == 3 and set(locked["packages"]) == {""}
            and package.get("name") and package.get("version")
            and all(package.get(key) == locked.get(key) == locked_root.get(key)
                    for key in ("name", "version"))
            and not any(package.get(key) or locked_root.get(key) for key in _MANIFEST_POLICY)
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError) as error:
        raise ComponentUnavailable("JSTS_PACKAGE_LOCK_UNSUPPORTED") from error
    return JstsTestPlan(component, tests, sources, manifest, lock, sha256(files[lock]).hexdigest())


@dataclass(frozen=True)
class JstsEvidence:
    bundle: ContractBundle
    facts: dict


def observed_report(runtime: RuntimeResult) -> dict:
    data = runtime.jsts_report
    if not data or runtime.report_status != "COLLECTED" or not runtime.environment_sha256:
        return {}
    try:
        report = json.loads(data)
        if report.get("node") == _NODE and isinstance(report.get("test"), dict):
            return report
    except (ValueError, TypeError, AttributeError, RecursionError):
        pass
    return {}


def observe_tests(report: dict, suite: TestSuite, runtime: RuntimeResult) -> dict | None:
    try:
        test = report["test"]
        rc = test["exit_code"]
        if (
            test["version"] != _VITEST or test["complete"] is not True
            or type(rc) is not int or rc not in (0, 1)
            or runtime.container_exit_code != (20 if rc else 0)
        ):
            return None
        cases = test["cases"]
        if not isinstance(cases, list) or not all(
            isinstance(row, list) and len(row) == 2 and isinstance(row[0], str)
            and _CASE.fullmatch(row[0]) and row[1] in ("PASSED", "SKIPPED", "FAILED")
            for row in cases
        ):
            return None
        ids = [row[0] for row in cases]
        if not ids or len(ids) != len(suite.case_ids) or set(ids) != set(suite.case_ids):
            return None
        statuses = [row[1] for row in cases]
        passed, failed, skipped = (statuses.count(key) for key in ("PASSED", "FAILED", "SKIPPED"))
        if bool(rc) != bool(failed):
            return None
        return {
            "outcome": "FAILED" if failed else "UNVERIFIED" if skipped else "PASSED",
            "total": len(ids), "passed": passed, "failed": failed, "skipped": skipped,
        }
    except (KeyError, TypeError, ValueError):
        return None


def _coverage(report, paths):
    try:
        data = report["coverage"]
        if data["version"] != _COVERAGE or not paths or set(data["files"]) != set(paths):
            return None
        covered = total = 0
        for entries in data["files"].values():
            if not isinstance(entries, list) or not all(
                isinstance(row, list) and len(row) == 2 and type(row[0]) is int and row[0] > 0
                and type(row[1]) is int and row[1] >= 0 for row in entries
            ):
                return None
            if len(entries) != len({row[0] for row in entries}):
                return None
            covered += sum(hit > 0 for _, hit in entries)
            total += len(entries)
        if not total:
            return None
        return {"covered": covered, "lines": total, "percent": round(100 * covered / total, 6)}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _identifier(prefix: str, *parts) -> str:
    return f"{prefix}:{canonical_sha256(list(parts))}"


def collect_evidence(
    bundle: ContractBundle, runtime: RuntimeResult, plan: JstsTestPlan, suite: TestSuite,
    command_sha: str, report: dict, test: dict | None,
) -> JstsEvidence:
    base = bundle.records[0].model_dump(
        mode="json", include={"schema_version", "scope", "recorded_at", "subject_sha256"},
    )
    component = plan.component
    records = Records(
        base, _identifier, component.component_id, {}, {}, language=component.language,
    )
    config = {
        "component_id": component.component_id, "scope": component.root,
        "package_lock_sha256": plan.lock_sha256, "command_sha256": command_sha,
    }
    facts = {
        "test": {"outcome": "UNVERIFIED"}, "coverage": {"percent": None},
        "build": {"status": "UNVERIFIED"}, "package_lock_sha256": plan.lock_sha256,
    }
    states = {
        name: CapabilityState("UNAVAILABLE", "no verified observation in this sandbox run")
        for name in ("parse", "symbol", "dependency", "quality", "build", "test", "coverage")
    }
    states["safe_patch"] = CapabilityState("NOT_IMPLEMENTED", "ECMAScript patching is unverified")
    proofs = {}
    if test:
        tool = provenance("vitest", _VITEST, {**config, "test_paths": plan.tests})
        test_id = records.evidence("vitest", tool, {"result": test, "suite": suite.sha256})
        records.add(
            "TestResult", records.id("test", "vitest"), suite_id=suite.id,
            suite_sha256=suite.sha256,
            tool=tool, environment_sha256=runtime.environment_sha256, execution_status="COMPLETED",
            reason="FROZEN_TEST_CASE_SKIPPED" if test["skipped"] else None,
            evidence_ids=[test_id], **test,
        )
        states["test"] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["test"] = proof(tool, test_id, ("node", _NODE), ("vitest", _VITEST))
        facts["test"] = test

    # A passing or failing suite can supply coverage, but missing/partial runs do not.
    paths = tuple(plan.relative(path) for path in plan.sources)
    coverage = _coverage(report, paths) if test and test["outcome"] != "UNVERIFIED" else None
    if coverage:
        tool = provenance("@vitest/coverage-v8", _COVERAGE, {**config, "mode": "line"})
        coverage_id = records.evidence("v8", tool, {
            "measurements": coverage, "files": report["coverage"]["files"],
        })
        comparison = {
            "tool": tool, "rule_set_version": "vitest-v8-line-v1", "rule_set_reason": None,
            "measurement_scope_sha256": canonical_sha256({"paths": list(plan.sources)}),
            "environment_sha256": runtime.environment_sha256, "environment_reason": None,
            "test_suite_sha256": suite.sha256, "test_suite_state": "KNOWN",
        }
        metric = records.add(
            "Metric", records.id("metric", "line_coverage"), name="business_logic_line_coverage",
            unit="PERCENT", currency_code=None, value=coverage["percent"],
            phase=("BASELINE" if base["subject_sha256"] == bundle.scope.baseline_sha256
                   else "CANDIDATE"),
            measurement="MEASURED", reason=None, comparison=comparison,
            direction="HIGHER_IS_BETTER",
            population="NONE", denominator=None, attempt_ids=[], evidence_ids=[coverage_id],
        )
        metric["comparison_key"] = metric_comparison_key(metric)
        states["coverage"] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["coverage"] = proof(tool, coverage_id, ("node", _NODE), ("vitest", _VITEST))
        facts["coverage"] = coverage

    build = report.get("build")
    if (
        component.language == "TYPESCRIPT" and isinstance(build, dict)
        and build.get("version") == _TYPESCRIPT and build.get("status") in ("PASSED", "FAILED")
        and isinstance(build.get("codes"), list)
        and all(type(code) is int and 0 < code < 100_000 for code in build["codes"])
        and bool(build["codes"]) == (build["status"] == "FAILED")
    ):
        tool = provenance("typescript-compiler", _TYPESCRIPT, {**config, "mode": "noEmit"})
        facts["build"] = {"status": build["status"], "diagnostic_codes": build["codes"]}
        build_id = records.evidence("tsc", tool, facts["build"])
        states["build"] = CapabilityState("SUPPORTED", confidence=1.0)
        proofs["build"] = proof(tool, build_id, ("node", _NODE), ("typescript", _TYPESCRIPT))
    records.entries.extend(capability_records(
        record_base=base, identifier=_identifier, language=component.language,
        component_id=component.component_id, adapter_id=component.adapter_id,
        states=states, tool=None, toolchain=[], evidence_ids=[], proofs=proofs,
    ))
    payload = bundle.model_dump(mode="json")
    payload["records"].extend(records.entries)
    payload["artifacts"].extend(records.artifacts)
    payload["test_suites"].append(suite.model_dump(mode="json"))
    return JstsEvidence(validate_bundle(payload), facts)
