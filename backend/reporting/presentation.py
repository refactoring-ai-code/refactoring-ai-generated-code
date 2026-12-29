"""The values and labels shared by both downloadable report formats."""

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import chain


@dataclass(frozen=True)
class Table:
    title: str
    columns: tuple[str, ...]
    rows: Iterable[tuple]


def report_text(value: object) -> str:
    return "N/A" if value is None else str(value)


def report_identity(data: dict) -> tuple[tuple[str, str], ...]:
    return (
        ("Run", data["run_id"]),
        ("Source", data["version_id"]),
        ("Status", data["state"]),
    )


def _metric_rows(data: dict) -> Iterable[tuple]:
    for row in data["measurements"]:
        readings = []
        for side in ("before", "after"):
            reading = row[side]
            readings.extend((
                reading["measurement"], reading["id"], ", ".join(reading["evidence_ids"]),
            ))
        yield (
            row["label"], row["unit"], row["before"]["value"], row["after"]["value"],
            row["percent_change"], row["percentage_points"], row["status"], row["reason"],
            *readings,
        )


def report_tables(data: dict) -> Iterable[Table]:
    if "components" in data and "boundaries" in data:
        yield Table("Combined artifact", ("Binding", "Value"), (
            (key, data[key]) for key in ("analysis_id", "inventory", "subject",
                "first", "second", "zip_artifact_id", "security", "boundaries")
        ))
        yield Table("Existing scanner observations", ("Rule", "Input"), (
            (item[1], item[2]) for item in data["existing_findings"]
        ))
        yield Table("Validated components", ("Root", "Test count"), (
            (root or "Java root", len(ids)) for root, ids in data["components"].items()
        ))
        return
    yield Table(
        "Before and after",
        (
            "Measurement", "Unit", "Before", "After", "Change (%)", "Percentage points",
            "Comparison", "Reason", "Before status", "Before measurement ID", "Before evidence",
            "After status", "After measurement ID", "After evidence",
        ),
        _metric_rows(data),
    )
    if outcomes := data.get("unit_outcomes"):
        yield Table(
            "Unit outcomes", ("Outcome", "Count", "Total units"),
            ((label, outcomes[key], outcomes["denominator"]) for key, label in (
                ("solved", "Solved"), ("rejected", "Rejected"),
                ("kept_at_v0", "Kept at V0"), ("still_open", "Still open"),
            )),
        )
        yield Table(
            "Unit decisions", ("Job", "Stage", "Selected", "Result"),
            ((unit["job_id"], unit["stage"], "Yes" if unit["selected"] else "No",
              "Solved" if unit["solved"] else "Kept at V0") for unit in outcomes["units"]),
        )
    yield Table(
        "Attempts", ("Attempt", "Stage", "UTC time", "Transport failures"),
        (
            (item["attempt_id"], item["stage"], item["created_at"], item["transport_failure_count"])
            for item in data["attempts"]
        ),
    )
    yield Table(
        "Recorded new findings", ("Tool", "New findings", "Evidence or finding ID"),
        chain(
            ((item["tool"], item["new_findings"], item["evidence_id"])
             for item in data["new_quality_findings"]),
            (("Security", None, identifier) for identifier in data["new_security_finding_ids"]),
        ),
    )
    yield Table(
        "Run timeline", ("State", "UTC time"),
        ((item["target_state"], item["created_at"]) for item in data["timeline"]),
    )
