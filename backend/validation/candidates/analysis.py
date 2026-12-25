"""Independent, provenance-checked measurements for one candidate."""

import os
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import rfc8785

from backend.analyzers.quality.normalize import compare_quality_metrics, parse_report
from backend.analyzers.quality.runner import QualityAnalyzer
from backend.analyzers.security.pipeline import normalize
from backend.analyzers.security.scanners import TOOLS, Receipt, scan_tool
from backend.core.schemas.models import (
    Artifact,
    ComparisonContext,
    Confidence,
    Evidence,
    Finding,
    Metric,
    ToolProvenance,
)
from backend.core.schemas.validation import canonical_sha256, metric_comparison_key
from backend.language_adapters.cpp import adapter as cpp_adapter
from backend.language_adapters.csharp import adapter as csharp_adapter
from backend.language_adapters.go import adapter as go_adapter

_CONFIDENCE = Confidence(value=None, reason="Observed tool evidence, not a probability.")


@dataclass
class Measurements:
    artifacts: list = field(default_factory=list)
    records: list = field(default_factory=list)
    files: list = field(default_factory=list)
    payloads: dict[str, bytes] = field(default_factory=dict, repr=False)

    def proof(self, identity, name: str, tool: ToolProvenance, facts: dict) -> Evidence:
        payload = rfc8785.dumps(facts)
        digest = sha256(payload).hexdigest()
        artifact = Artifact(
            id=f"artifact:{digest}", sha256=digest, media_type="application/json",
            redaction="NO_SENSITIVE_CONTENT",
        )
        key = canonical_sha256([name, digest, identity["scope"].run_id,
                                identity["subject_sha256"], identity["recorded_at"]])
        record = Evidence(
            **identity, id=f"evidence:{key}",
            kind="Evidence", producer_kind="DETERMINISTIC_TOOL", actor_id=None, tool=tool,
            rule_id=None, model=None, artifact_id=artifact.id, location_ids=[], symbol_ids=[],
            verification="VERIFIED", confidence=_CONFIDENCE, redaction=artifact.redaction,
        )
        self.artifacts.append(artifact)
        self.records.append(record)
        self.payloads[artifact.id] = payload
        return record


@dataclass(frozen=True)
class Quality:
    outcome: str = "NOT_COMPARABLE"
    reason: str | None = "QUALITY_ANALYSIS_UNAVAILABLE"
    metric_ids: tuple[str, ...] = ()
    new_findings: int = 0


def measure_quality(
    collection, analyzer: QualityAnalyzer, baseline_root: Path, candidate_root: Path,
    paths: tuple[str, ...], target: Finding, locations: list, inputs: dict, identity: dict,
    original_metrics: list[Metric], *, cpp_component=None, cpp_runtime=None,
) -> Quality:
    """Measure the exact selected rule in the same manifest scope on both source trees."""
    tool_id = target.tool.tool_id
    if tool_id in {"roslyn", "go-types", "clang-tidy"}:
        return _measure_source_rule(collection, baseline_root, candidate_root, paths, target,
                                    locations, inputs, identity, original_metrics,
                                    cpp_component, cpp_runtime)
    target_paths = sorted(location.path for location in locations)
    if (
        tool_id not in {"pmd", "cpd"} or not target.rule_id or not target_paths
        or not set(target_paths) <= set(paths)
        or any(path not in inputs or not path.endswith(".java") for path in paths)
        or any(location.resolution != "RESOLVED" for location in locations)
    ):
        return Quality(reason="TARGET_SCOPE_UNVERIFIED")
    try:
        runs = [next(run for run in analyzer.run(root, paths) if run.tool_id == tool_id)
                for root in (baseline_root, candidate_root)]
        before, after = runs
        if any(run.reason or not run.raw or not run.environment_sha256 for run in runs):
            return Quality()
        tool = ToolProvenance(**before.provenance())
        rule_set = "genesis-java-quality-v1" if tool_id == "pmd" else "cpd-java-v1"
        original_name = "pmd_finding_count" if tool_id == "pmd" else "cpd_duplicate_line_count"
        source_scope = canonical_sha256({
            "language": "JAVA", "paths": list(paths), "definition": original_name,
        })
        if (
            tool != target.tool or before.provenance() != after.provenance()
            or before.environment_sha256 != after.environment_sha256
            or any(sha256(run.raw).hexdigest() != run.report_sha256 for run in runs)
            or not any(
                metric.phase == "BASELINE" and metric.measurement == "MEASURED"
                and metric.name == original_name and metric.comparison.tool == tool
                and metric.comparison.rule_set_version == rule_set
                and metric.comparison.measurement_scope_sha256 == source_scope
                and metric.comparison.environment_sha256 == before.environment_sha256
                for metric in original_metrics
            )
        ):
            return Quality(reason="QUALITY_PROVENANCE_MISMATCH")
        observations = [list(parse_report(run, set(paths)).values()) for run in runs]
    except (ElementTree.ParseError, KeyError, OSError, StopIteration, ValueError):
        return Quality(reason="QUALITY_REPORT_UNVERIFIED")

    def key(item):
        return item.rule, tuple(sorted(position.path for position in item.positions))

    target_key = target.rule_id, tuple(target_paths)
    matched = [[item for item in items if key(item) == target_key] for items in observations]
    location_keys = sorted((item.path, item.start_line) for item in locations)
    if len(matched[0]) != 1 or sorted(
        (item.path, item.start_line) for item in matched[0][0].positions
    ) != location_keys:
        return Quality(reason="BASELINE_TARGET_NOT_UNIQUE")
    before_counts, after_counts = (Counter(map(key, items)) for items in observations)
    new_count = sum((after_counts - before_counts).values())
    context = ComparisonContext(
        tool=tool, rule_set_version=rule_set, rule_set_reason=None,
        measurement_scope_sha256=canonical_sha256([source_scope, target_key]),
        environment_sha256=before.environment_sha256, environment_reason=None,
        test_suite_sha256=None, test_suite_state="NOT_APPLICABLE",
    )
    metrics = []
    for phase, rows, run in zip(("BASELINE", "CANDIDATE"), matched, runs, strict=True):
        subject = identity["scope"].baseline_sha256 if phase == "BASELINE" else (
            identity["subject_sha256"]
        )
        base = {**identity, "subject_sha256": subject}
        facts = {
            "subject_sha256": subject, "target_rule": target.rule_id, "occurrences": len(rows),
            "report_sha256": run.report_sha256, "new_findings": new_count,
            "context": context.model_dump(mode="json"),
        }
        proof = collection.proof(base, "quality", tool, facts)
        fields = {
            "name": "target_rule_occurrences", "unit": "COUNT", "currency_code": None,
            "direction": "LOWER_IS_BETTER", "comparison": context.model_dump(mode="json"),
        }
        metrics.append(Metric(
            **base, **fields, kind="Metric", id=f"metric:{canonical_sha256([proof.id])}",
            phase=phase, value=float(len(rows)), measurement="MEASURED", reason=None,
            comparison_key=metric_comparison_key(fields), population="NONE", denominator=None,
            evidence_ids=[proof.id], attempt_ids=[],
        ))
    collection.records.extend(metrics)
    return Quality(compare_quality_metrics(*metrics), None, tuple(m.id for m in metrics), new_count)


def _measure_source_rule(
    collection, baseline_root, candidate_root, paths, target, locations, inputs,
    identity, original_metrics, cpp_component, cpp_runtime,
):
    go = target.tool.tool_id == "go-types"
    cpp = target.tool.tool_id == "clang-tidy"
    extensions = tuple(cpp_adapter.CPP_SUFFIXES) if cpp else (".go" if go else ".cs",)
    if (not paths or len(locations) != 1 or locations[0].resolution != "RESOLVED"
        or locations[0].path not in paths
        or any(path not in inputs or not path.endswith(extensions) for path in paths)):
        return Quality(reason="TARGET_SCOPE_UNVERIFIED")
    adapter = cpp_adapter if cpp else go_adapter if go else csharp_adapter
    metric_name = adapter.METRIC if cpp or go else "roslyn_warning_count"
    before = {path: inputs[path] for path in paths}
    after = {path: candidate_root.joinpath(path).read_bytes() for path in paths}
    if any(baseline_root.joinpath(path).read_bytes() != before[path] for path in paths):
        return Quality(reason="QUALITY_BASELINE_UNVERIFIED")
    module = go_adapter.module_inputs(paths, inputs) if go else None
    if go and not module:
        return Quality(reason="GO_MODULE_UNVERIFIED")
    if cpp:
        if cpp_component is None or not set(paths) <= set(cpp_component.paths):
            return Quality(reason="CPP_COMPONENT_UNVERIFIED")
        before = inputs
        after = {path: candidate_root.joinpath(path).read_bytes() for path in inputs}
        reports = [
            adapter.run_sources(cpp_component.root, cpp_component.paths, data, cpp_runtime)[0]
            for data in (before, after)
        ]
    else:
        reports = [
            adapter.run_sources(data, module)[0] if go else adapter.run_sources(data)[0]
            for data in (before, after)
        ]
    if any(report is None for report in reports):
        return Quality(reason="QUALITY_REPORT_UNVERIFIED")
    contexts = [
        ComparisonContext.model_validate(adapter.quality_context(report, paths))
        for report in reports
    ]
    context = contexts[0]
    if (context != contexts[1] or context.tool != target.tool or not any(
        metric.name == metric_name and metric.phase == "BASELINE"
        and metric.measurement == "MEASURED" and metric.comparison == context
        for metric in original_metrics
    )):
        return Quality(reason="QUALITY_PROVENANCE_MISMATCH")
    warnings = [adapter.quality_warnings(report, raw)
                for report, raw in zip(reports, (before, after), strict=True)]
    if any(items is None for items in warnings):
        return Quality(reason="QUALITY_REPORT_UNVERIFIED")
    return _compare_warnings(
        collection, identity, context, warnings, target, locations,
        {"clang-tidy": "cpp", "go-types": "go", "roslyn": "roslyn"}[target.tool.tool_id],
    )


def _compare_warnings(collection, identity, context, warnings, target, locations, tool):
    if not locations or len(locations) > 6:
        return Quality(reason="TARGET_SCOPE_UNVERIFIED")
    selected = (locations[0].path, target.rule_id)
    spans = {(loc.start_line, loc.start_column, loc.end_line, loc.end_column)
             for loc in locations if loc.path == selected[0] and loc.resolution == "RESOLVED"}
    initial, current = (Counter((path, rule) for path, rule, _ in rows) for rows in warnings)
    if (len(spans) != len(locations) or initial[selected] != len(spans)
            or any((*selected, span) not in warnings[0] for span in spans)):
        return Quality(reason="BASELINE_TARGET_NOT_UNIQUE")
    # A smaller count is insufficient for one atomic finding spanning multiple units.
    if len(locations) > 1 and current[selected]:
        return Quality(reason="ATOMIC_TARGET_REMAINS")
    new_count = sum((current - initial).values())
    narrowed = context.model_copy(update={
        "measurement_scope_sha256": canonical_sha256([context.measurement_scope_sha256, selected]),
    })
    metrics = []
    for phase, count, subject in (
        ("BASELINE", initial[selected], identity["scope"].baseline_sha256),
        ("CANDIDATE", current[selected], identity["subject_sha256"]),
    ):
        base = {**identity, "subject_sha256": subject}
        label = tool + "-candidate-quality"
        evidence = collection.proof(base, label, narrowed.tool, {
            "subject_sha256": subject, "target_rule": target.rule_id, "occurrences": count,
            "new_findings": new_count, "context": narrowed.model_dump(mode="json"),
        })
        fields = {
            "name": "target_rule_occurrences", "unit": "COUNT", "currency_code": None,
            "direction": "LOWER_IS_BETTER", "comparison": narrowed.model_dump(mode="json"),
        }
        metrics.append(Metric(
            **base, **fields, kind="Metric", id=f"metric:{canonical_sha256([evidence.id])}",
            phase=phase, value=float(count), measurement="MEASURED", reason=None,
            comparison_key=metric_comparison_key(fields), population="NONE", denominator=None,
            evidence_ids=[evidence.id], attempt_ids=[],
        ))
    collection.records.extend(metrics)
    return Quality(compare_quality_metrics(*metrics), None,
                   tuple(item.id for item in metrics), new_count)


@dataclass(frozen=True)
class Security:
    status: str
    reason: str | None
    execution: str
    evidence_ids: tuple[str, ...]
    finding_ids: tuple[str, ...]
    new_finding_ids: tuple[str, ...]


def _scan(sources: dict[str, bytes], advisory_cache: Path | None, language=None) -> list[Receipt]:
    from backend.analyzers.security.script_tools import scan_profile

    with TemporaryDirectory(prefix="genesis-candidate-scan-") as folder:
        return [
            scan_profile(Path(folder), sources, advisory_cache, language)
            if language and tool == "osv-scanner"
            else scan_tool(tool, Path(folder), sources, advisory_cache)
            for tool in TOOLS
        ]


def _observation_keys(receipts: list[Receipt], sources: dict[str, bytes]):
    for receipt in receipts:
        for finding in receipt.observations:
            snippet = None
            if finding.offsets:
                start, end = finding.offsets
                snippet = sha256(sources[finding.path][start:end]).hexdigest()
            yield receipt.tool, finding.rule, finding.path, snippet


def measure_security(
    collection: Measurements, metadata: dict, before: dict[str, bytes],
    after: dict[str, bytes], identity: dict, language=None,
) -> Security:
    configured = os.environ.get("GENESIS_OSV_CACHE")
    cache = Path(configured) if configured else None
    try:
        baseline, candidate = _scan(before, cache, language), _scan(after, cache, language)
        subject = identity["subject_sha256"]
        scan = normalize({**metadata, "manifest_sha256": subject}, after, candidate)
    except (OSError, ValueError):
        return Security("UNAVAILABLE", "SCANNER_UNAVAILABLE", "UNAVAILABLE", (), (), ())
    comparable = True
    for left, right in zip(baseline, candidate, strict=True):
        if (
            left.status != "COMPLETED" or right.status != "COMPLETED"
            or not left.version or not left.config_sha256
            or (left.tool, left.version, left.config_sha256, left.included)
            != (right.tool, right.version, right.config_sha256, right.included)
        ):
            comparable = False
    public = scan.public
    proof_ids = []
    finding_ids = []
    findings_by_evidence = {row["evidence_id"]: row for row in public["findings"]}
    summaries = {summary["tool"]["tool_id"]: summary for summary in public["scanners"]}
    artifacts = {artifact.id: artifact for artifact in scan.bundle.artifacts}
    for record in scan.bundle.records:
        collection.records.append(record.model_copy(update={"scope": identity["scope"]}))
        if isinstance(record, Evidence):
            proof_ids.append(record.id)
            summary = summaries[record.tool.tool_id]
            observation = findings_by_evidence.get(record.id)
            facts = observation["receipt"] if observation else {
                "scope": public["scope"], "tool": summary["tool"], "rule_id": None,
                "status": summary["status"], "scope_sha256": summary["scope_sha256"],
                "excerpt": None,
            }
            collection.payloads[record.artifact_id] = rfc8785.dumps(facts)
        if isinstance(record, Finding):
            finding_ids.append(record.id)
    collection.artifacts.extend(artifacts.values())
    collection.files.extend(scan.bundle.files)
    existing = Counter(_observation_keys(baseline, before))
    new = []
    for key, finding in zip(_observation_keys(candidate, after), public["findings"], strict=True):
        if existing[key]:
            existing[key] -= 1
        else:
            new.append(finding["id"])
    facts = {
        "subject_sha256": subject, "baseline_sha256": identity["scope"].baseline_sha256,
        "new_finding_ids": new, "comparable": comparable, "baseline": [
            {"tool": item.tool, "version": item.version, "config": item.config_sha256,
             "status": item.status, "included": list(item.included), "reason": item.reason}
            for item in baseline
        ],
    }
    observed = next(
        (item for item in scan.bundle.records
         if isinstance(item, Evidence) and item.verification == "VERIFIED"), None,
    )
    if observed:
        proof_ids.append(collection.proof(identity, "security-comparison", observed.tool, facts).id)
    status = public["status"] if comparable else "INCOMPLETE"
    complete = status in {"CLEAN", "FINDINGS"}
    return Security(
        status, None if complete else "SECURITY_SCOPE_OR_SCAN_INCOMPLETE",
        "COMPLETED" if complete else "UNAVAILABLE",
        tuple(proof_ids), tuple(finding_ids), tuple(new),
    )
