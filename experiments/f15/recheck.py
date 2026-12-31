"""Supplementary independent tracing without modifying the frozen run records."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import study

monitor = """
seen=set()
def observe(frame,event,arg):
    if frame.f_code.co_filename=='/tmp/unit.py' and event=='line':
        seen.add(frame.f_lineno)
    return observe
sys.settrace(observe)
"""
study.CHECK = (
    study.CHECK.replace("runner=trace.Trace(count=True,trace=False)", monitor)
    .replace("runner.runfunc(scope[fn.name],v)", "scope[fn.name](v)")
    .replace(
        "seen={n for p,n in runner.results().counts if p=='/tmp/unit.py'}",
        "sys.settrace(None)",
    )
)


def verify(row):
    path = study.PRIVATE
    name = row["name"]
    obj = study.load(path / (name + ".json"))
    assert study.digest(path / (name + ".json")) == row["baseline"]
    items = []
    for label in ["V0", *study.ORDER]:
        code = (
            obj["code"]
            if label == "V0"
            else study.load(path / label / (name + ".json"))["code"]
        )
        expected = (
            row["source"]
            if label == "V0"
            else study.load(path / label / (name + ".result"))["candidate"]
        )
        assert study.sha(code) == expected
        out = study.check(name, code, obj["tests"])
        assert out["passed"] and out["covered"] > 0
        items.append(
            dict(
                run=label,
                task=name,
                source=expected,
                covered=out["covered"],
                lines=out["lines"],
                observations=[h["code"] for h in out["hits"]],
                passed=out["passed"],
            )
        )
    return items


if __name__ == "__main__":
    protocol = study.load(Path("metrics/f15-protocol.json"))
    with ThreadPoolExecutor(3) as pool:
        rows = [r for group in pool.map(verify, protocol["tasks"]) for r in group]
    study.save(Path("results/f15/coverage-recheck.json"), rows)
    for label in ["V0", *study.ORDER]:
        selected = [r for r in rows if r["run"] == label]
        print(
            label,
            len(selected),
            sum(r["covered"] for r in selected),
            sum(r["lines"] for r in selected),
        )
