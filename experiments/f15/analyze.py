"""Strict aggregate for the frozen paired study."""

import hashlib
import json
import statistics
from pathlib import Path

FIELDS = set(
    "task run context before after outcome input output cost kept success rules passed covered lines branches candidate seconds error".split()
)


def summarize(tasks, runs, manifest):
    expected = {t["name"]: t for t in tasks if t["status"] == "INCLUDED"}
    if len(expected) < 12 or len(set(t["name"] for t in tasks)) != len(tasks):
        raise ValueError("invalid cohort")
    keys = {mode + str(i) for mode in ("SEQ", "PAR") for i in (1, 2, 3)}
    indexed = {r["run"]: r for r in runs}
    if len(runs) != 6 or set(indexed) != keys:
        raise ValueError("missing or duplicate repetition")
    rows = []
    for label, run in indexed.items():
        if run["manifest"] != manifest or run["seconds"] <= 0:
            raise ValueError("different freeze or invalid duration")
        if [r["task"] for r in run["rows"]] != list(expected):
            raise ValueError("task mismatch")
        for r in run["rows"]:
            task = expected[r["task"]]
            if set(r) - FIELDS or r["context"] != task["context"] or r["run"] != label:
                raise ValueError("unregistered field or unmatched pair")
            if r["before"] != len(task["rules"]) or r["before"] < 1:
                raise ValueError("incorrect denominator")
            if r["outcome"] not in ("ERROR", "REJECTED", "ACCEPTED"):
                raise ValueError("unrecognized outcome")
            if r["kept"] != (r["outcome"] != "ACCEPTED"):
                raise ValueError("V0 mismatch")
            if r["success"] != (
                not r["kept"] and r["passed"] and 2 * r["after"] <= r["before"]
            ):
                raise ValueError("invalid success")
            rows.append(r)
    pairs = [
        indexed[f"SEQ{i}"]["seconds"] / indexed[f"PAR{i}"]["seconds"]
        if all(
            row["outcome"] == "ACCEPTED"
            for mode in ("SEQ", "PAR")
            for row in indexed[f"{mode}{i}"]["rows"]
        )
        else None
        for i in (1, 2, 3)
    ]
    valid = [speed for speed in pairs if speed is not None]
    comparable = [r for r in rows if r["after"] is not None]
    before = sum(r["before"] for r in comparable)
    after = sum(r["after"] if not r["kept"] else r["before"] for r in comparable)
    return dict(
        planned=len(expected) * 6,
        started=len(rows),
        completed=len(comparable),
        successes=sum(r["success"] for r in rows),
        kept=sum(r["kept"] for r in rows),
        findings_before=before,
        findings_final=after,
        reduction=1 - after / before if before else None,
        paired_speedup=pairs,
        median_speedup=statistics.median(valid) if valid else None,
        valid_pairs=len(valid),
        mean_speedup=statistics.mean(valid) if valid else None,
        range_speedup=[min(valid), max(valid)] if valid else None,
        wall_seconds={k: r["seconds"] for k, r in indexed.items()},
        measured_input=sum(r["input"] for r in rows if r["input"] is not None),
        measured_output=sum(r["output"] for r in rows if r["output"] is not None),
        missing_usage=sum(r["input"] is None for r in rows),
        cost=None,
    )


if __name__ == "__main__":
    p = Path("metrics/f15-protocol.json")
    data = json.loads(p.read_text())
    runs = [
        json.loads((Path("results/f15") / (name + ".json")).read_text())
        for name in data["order"]
    ]
    stats = summarize(data["tasks"], runs, hashlib.sha256(p.read_bytes()).hexdigest())
    Path("results/f15/summary.json").write_text(
        json.dumps(stats, indent=2) + "\n", newline="\n"
    )
    print(stats)
