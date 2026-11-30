"""Build CIR 1.0.0 evidence from verified Java pilot execution facts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Literal

import rfc8785

from backend.core.schemas.models import (
    Artifact,
    Capability,
    ComparisonContext,
    Confidence,
    ContractBundle,
    Evidence,
    Metric,
    TestResult,
    TestSuite,
    ToolchainRequirement,
    ToolProvenance,
)
from backend.core.schemas.validation import canonical_sha256, metric_comparison_key, validate_bundle
from backend.validation.sandbox.docker import RuntimeResult

from .java_pilot import (
    CHARACTERIZATION_TEST,
    FIXED_TEST,
    JACOCO_VERSION,
    MAVEN_VERSION,
    SUREFIRE_VERSION,
)
from .java_reports import TestObservation, observed_coverage


@dataclass(frozen=True)
class PilotEvidence:
    bundle: ContractBundle
    facts: dict
    frozen_manifest: bytes | None
    comparison_baseline: ContractBundle | None = None


def _freeze(tests: TestObservation, hashes: dict[str, str]) -> tuple[TestSuite, bytes]:
    case_ids = [case.id for case in tests.cases]
    manifest = rfc8785.dumps({
        "case_ids": case_ids,
        "files": [
            {"path": path, "sha256": hashes[path]}
            for path in (FIXED_TEST, CHARACTERIZATION_TEST) if path in hashes
        ],
    })
    digest = sha256(manifest).hexdigest()
    return TestSuite(id=f"suite:{digest}", sha256=digest, case_ids=case_ids), manifest


def pilot_evidence(
    base: ContractBundle, runtime: RuntimeResult, operation: str, command_sha256: str,
    hashes: dict[str, str], suite: TestSuite | None, tests: TestObservation, *, baseline: bool,
    comparison_baseline: ContractBundle | None = None,
) -> PilotEvidence:
    coverage = observed_coverage(runtime, operation)
    frozen_manifest = None
    if operation == "characterize" and tests.outcome == "PASSED":
        suite, frozen_manifest = _freeze(tests, hashes)

    scope = base.scope
    recorded_at = base.records[0].recorded_at
    identity = {
        "schema_version": "1.0.0", "scope": scope, "recorded_at": recorded_at,
        "subject_sha256": scope.baseline_sha256,
    }
    artifacts = list(base.artifacts)
    records = list(base.records)
    test_reason = tests.reason
    if tests.outcome == "FAILED" and baseline:
        test_reason = "BASELINE_TEST_FAILURE"
    facts = {
        "build": (
            {"execution_status": runtime.status, "reason": runtime.reason}
            if operation == "build" else None
        ),
        "test": {
            **asdict(tests), **tests.counts, "reason": test_reason,
            "suite_sha256": suite.sha256 if suite else None,
        },
        "coverage": {
            **asdict(coverage), "denominator": coverage.denominator,
            "percent": coverage.percent, "target_percent": 80, "target_met": coverage.target_met,
        },
        "report_sha256": {
            "surefire": [sha256(data).hexdigest() for data in runtime.java_reports.junit],
            "jacoco": (
                sha256(runtime.java_reports.jacoco).hexdigest()
                if runtime.java_reports.jacoco else None
            ),
        } if runtime.java_reports else None,
    }

    def identifier(kind: str, *values) -> str:
        return f"{kind}:{canonical_sha256([scope.run_id, recorded_at, *values])}"

    def provenance(name: str, version: str) -> ToolProvenance:
        observed = runtime.container_exit_code in (0, 20)
        return ToolProvenance(
            tool_id=name, version=version if observed else None,
            version_reason=None if observed else "Tool execution not observed.",
            config_sha256=command_sha256, config_reason=None,
        )

    def evidence(category: str, tool: ToolProvenance) -> str:
        digest = canonical_sha256(facts[category])
        artifact = Artifact(
            id=f"artifact:{digest}", sha256=digest, media_type="application/json",
            redaction="NO_SENSITIVE_CONTENT",
        )
        if artifact not in artifacts:
            artifacts.append(artifact)
        evidence_id = identifier("evidence", category, digest)
        records.append(Evidence(
            **identity, id=evidence_id, kind="Evidence", producer_kind="DETERMINISTIC_TOOL",
            actor_id=None, tool=tool, rule_id=None, model=None, artifact_id=artifact.id,
            location_ids=[], symbol_ids=[], verification="VERIFIED",
            confidence=Confidence(value=None, reason="Observed isolated execution."),
            redaction=artifact.redaction,
        ))
        return evidence_id

    def capability(
        name: Literal["build", "test", "coverage"], tool: ToolProvenance,
        evidence_id: str | None, reason: str | None,
    ) -> None:
        records.append(Capability(
            **identity, id=identifier("capability", name), kind="Capability", language="JAVA",
            component_id="component:java-inventory-v0", capability=name,
            status="SUPPORTED" if evidence_id else "UNAVAILABLE",
            confidence=Confidence(value=None, reason="One bounded pilot component."),
            tool=tool, toolchain=[
                ToolchainRequirement(name="temurin", version="21.0.9+10",
                                     status="AVAILABLE", reason=None),
                ToolchainRequirement(name="maven", version=MAVEN_VERSION,
                                     status="AVAILABLE", reason=None),
            ] if evidence_id else [], evidence_ids=[evidence_id] if evidence_id else [],
            limitations=["Java inventory pilot scope."], reason=reason if not evidence_id else None,
        ))

    if operation == "build":
        tool = provenance("maven", MAVEN_VERSION)
        proof_id = evidence("build", tool) if runtime.status == "COMPLETED" else None
        capability("build", tool, proof_id, runtime.reason)
    else:
        test_tool = provenance("maven-surefire", SUREFIRE_VERSION)
        test_proof = None
        if suite is not None:
            completed = bool(tests.cases) and runtime.environment_sha256 is not None
            if completed and tests.outcome == "FAILED" and not baseline:
                reference_records = comparison_baseline.records if comparison_baseline else ()
                reference = next(
                    (record for record in reference_records if isinstance(record, TestResult)),
                    None,
                )
                test_reason = classify_test_failure(
                    reference, subject_sha256=scope.baseline_sha256, suite=suite,
                    tool=test_tool, environment_sha256=runtime.environment_sha256,
                )
                facts["test"]["reason"] = test_reason
                if reference is not None and test_reason == "REGRESSION":
                    facts["test"]["baseline_test_result_id"] = reference.id
            test_proof = evidence("test", test_tool) if completed else None
            counts = tests.counts if completed else dict.fromkeys(tests.counts)
            records.append(TestResult(
                **identity, id=identifier("test", suite.sha256), kind="TestResult",
                suite_id=suite.id, suite_sha256=suite.sha256, tool=test_tool,
                environment_sha256=runtime.environment_sha256,
                execution_status="COMPLETED" if completed else "NOT_RUN",
                outcome=tests.outcome if completed else "UNVERIFIED",
                reason=test_reason if completed else test_reason or "ENVIRONMENT_UNVERIFIED",
                evidence_ids=[test_proof] if test_proof else [], **counts,
            ))
        capability("test", test_tool, test_proof, test_reason or "SUITE_UNVERIFIED")

        coverage_tool = provenance("jacoco", JACOCO_VERSION)
        coverage_proof = (
            evidence("coverage", coverage_tool) if coverage.percent is not None else None
        )
        comparison = ComparisonContext(
            tool=coverage_tool, rule_set_version="LINE-v1", rule_set_reason=None,
            measurement_scope_sha256=canonical_sha256(coverage.files),
            environment_sha256=runtime.environment_sha256,
            environment_reason=None if runtime.environment_sha256 else "Sandbox not verified.",
            test_suite_sha256=suite.sha256 if suite else None,
            test_suite_state="KNOWN" if suite else "UNKNOWN",
        )
        fields = {
            "name": "business_logic_line_coverage", "unit": "PERCENT", "currency_code": None,
            "direction": "HIGHER_IS_BETTER", "comparison": comparison.model_dump(mode="json"),
        }
        records.append(Metric(
            **identity, id=identifier("metric", "coverage"), kind="Metric", **fields,
            phase="BASELINE" if baseline else "CANDIDATE", value=coverage.percent,
            measurement=(
                "MEASURED" if coverage_proof else
                "NOT_APPLICABLE" if coverage.denominator == 0 else "UNAVAILABLE"
            ),
            reason=coverage.reason, comparison_key=metric_comparison_key(fields),
            population="NONE", denominator=None, attempt_ids=[],
            evidence_ids=[coverage_proof] if coverage_proof else [],
        ))
        capability("coverage", coverage_tool, coverage_proof, coverage.reason)

    bundle = validate_bundle(ContractBundle(
        schema_version="1.0.0", mode="INTERCHANGE", scope=scope, files=base.files,
        artifacts=artifacts, test_suites=[suite] if suite else [], attempts=[], records=records,
    ))
    return PilotEvidence(bundle, facts, frozen_manifest, comparison_baseline)


def classify_test_failure(
    baseline: TestResult | None, *, subject_sha256: str, suite: TestSuite,
    tool: ToolProvenance, environment_sha256: str | None,
) -> str:
    """A regression requires comparable evidence of an earlier passing baseline."""
    if (
        baseline is not None and environment_sha256 is not None
        and baseline.outcome == "PASSED" and baseline.execution_status == "COMPLETED"
        and baseline.subject_sha256 != subject_sha256
        and baseline.suite_sha256 == suite.sha256
        and baseline.tool == tool
        and baseline.environment_sha256 == environment_sha256
    ):
        return "REGRESSION"
    return "BASELINE_COMPARISON_UNVERIFIED"
