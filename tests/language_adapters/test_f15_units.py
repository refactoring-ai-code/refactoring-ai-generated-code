"""Unit planning only. These tests do not count as real provider evidence."""

from hashlib import sha256

from backend.core.schemas.models import (
    ContractBundle,
    Finding,
    IssueSelection,
    SourceLocation,
    Symbol,
)
from backend.refactoring.providers import Failure
from backend.refactoring.units import UnitPlan, plan_units

RAW = b"def a(): return 1\r\ndef b(): return 2\r\n"


def plan(raw=RAW, callables=frozenset({"a", "b"})):
    def location(key, line, start, end):
        return SourceLocation.model_construct(
            id=key, file_id="file:one", file_sha256=sha256(RAW).hexdigest(),
            path="one.py", resolution="RESOLVED", start_line=line, end_line=line,
            start_column=start, end_column=end, symbol_id=None,
        )

    records = []
    for line, name in enumerate(("a", "b"), 1):
        records.extend([
            location("decl-" + name, line, 1, 18),
            Symbol.model_construct(id=name, location_id="decl-" + name, resolution="RESOLVED"),
            location("body-" + name, line, 17, 18),
        ])
    findings = {
        "two": ["body-a"], "one": ["body-a"], "three": ["body-b"],
        "pair": ["body-b", "body-a"], "missing": ["unknown"],
    }
    records.append(SourceLocation.model_construct(
        id="unknown", file_id=None, resolution="UNRESOLVED",
    ))
    records.extend(Finding.model_construct(id=k, location_ids=v) for k, v in findings.items())
    selection = IssueSelection.model_construct(id="gate", selected_finding_ids=list(findings))
    catalog = ContractBundle.model_construct(records=[*records, selection])
    return plan_units(catalog, selection, {"one.py": raw}, callables)


def test_one_job_per_range_and_multi_location_target():
    assert plan() == (
        UnitPlan(("one", "two"), ("a",)),
        UnitPlan(("pair",), ("a", "b")),
        UnitPlan(("three",), ("b",)),
        UnitPlan(("missing",), (), Failure.CONTEXT_REQUIRED),
    )


def test_stale_v0_never_resolves():
    jobs = plan(RAW.replace(b"1", b"3"))
    assert len(jobs) == 5
    assert all(job.failure == Failure.CONTEXT_REQUIRED for job in jobs)


def test_non_callable_does_not_widen_scope_or_block_independent_target():
    jobs = plan(callables=frozenset({"b"}))
    assert jobs[0] == UnitPlan(("three",), ("b",))
    assert len(jobs) == 5
    assert all(job.failure == Failure.CONTEXT_REQUIRED for job in jobs[1:])
