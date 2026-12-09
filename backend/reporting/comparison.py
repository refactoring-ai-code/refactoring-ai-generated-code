"""Compare persisted CIR metrics using explicit reproducibility inputs."""

from collections import defaultdict

from backend.core.schemas.models import Evidence, Metric
from backend.core.schemas.validation import metric_comparison_key

LABELS = {
    "target_rule_occurrences": "Selected rule occurrences",
    "pmd_finding_count": "PMD findings",
    "cpd_duplicate_line_count": "Duplicate lines",
    "business_logic_line_coverage": "Business logic line coverage",
    "cyclomatic_complexity": "Cyclomatic complexity",
}


def _observation(metric: Metric | None, proofs: dict[str, Evidence]) -> dict:
    if metric is None:
        return {"id": None, "value": None, "measurement": "MISSING", "evidence_ids": []}
    ids = [
        key for key in metric.evidence_ids
        if (proof := proofs.get(key)) is not None
        and proof.scope == metric.scope
        and proof.subject_sha256 == metric.subject_sha256
        and proof.tool == metric.comparison.tool
    ]
    if metric.measurement == "MEASURED" and len(ids) != len(metric.evidence_ids):
        return {
            "id": metric.id, "value": None, "measurement": "EVIDENCE_UNAVAILABLE",
            "evidence_ids": [],
        }
    return {
        "id": metric.id, "value": metric.value, "measurement": metric.measurement,
        "evidence_ids": ids,
    }


def _reason(before, after, left, right) -> str | None:
    if before is None or after is None:
        return "MEASUREMENT_MISSING"
    if any(metric.denominator == 0 or metric.reason == "ZERO_LINES" for metric in (before, after)):
        return "ZERO_MEASUREMENT_DENOMINATOR"
    if left["measurement"] != "MEASURED" or right["measurement"] != "MEASURED":
        return "MEASUREMENT_UNAVAILABLE"
    for metric in (before, after):
        context = metric.comparison
        if not (
            context.tool.version and context.tool.config_sha256
            and context.rule_set_version and context.environment_sha256
            and context.test_suite_state != "UNKNOWN"
        ):
            return "FINGERPRINT_UNAVAILABLE"
        if metric.comparison_key != metric_comparison_key(metric):
            return "INVALID_FINGERPRINT"
    if before.scope != after.scope or before.comparison_key != after.comparison_key:
        return "CONTEXT_MISMATCH"
    return None


def comparison_row(name, before, after, proofs) -> dict:
    left, right = _observation(before, proofs), _observation(after, proofs)
    unit = (before or after).unit if before or after else (
        "PERCENT" if name == "business_logic_line_coverage" else "COUNT"
    )
    reason = _reason(before, after, left, right)
    result = {
        "label": LABELS[name], "unit": unit, "before": left, "after": right,
        "status": "NOT_COMPARABLE" if reason else "COMPARABLE",
        "reason": reason, "percent_change": None, "percentage_points": None,
    }
    if reason is None:
        delta = right["value"] - left["value"]
        if left["value"] != 0:
            result["percent_change"] = 100 * (delta / left["value"])
        if unit == "PERCENT":
            result["percentage_points"] = delta
    return result


def comparisons(metrics: list[Metric], proofs: dict[str, Evidence]) -> list[dict]:
    by_name = defaultdict(dict)
    for metric in metrics:
        if metric.name in LABELS:
            by_name[metric.name].setdefault(metric.comparison_key, {})[metric.phase] = metric

    rows = []
    for name in LABELS:
        groups = list(by_name[name].values())
        if not groups and name == "target_rule_occurrences":
            continue
        if groups and all(len(group) == 1 for group in groups):
            before = [group["BASELINE"] for group in groups if "BASELINE" in group]
            after = [group["CANDIDATE"] for group in groups if "CANDIDATE" in group]
            if len(before) == len(after) == 1:
                groups = [{"BASELINE": before[0], "CANDIDATE": after[0]}]
        rows.extend(
            comparison_row(name, group.get("BASELINE"), group.get("CANDIDATE"), proofs)
            for group in groups or [{}]
        )
    return rows
