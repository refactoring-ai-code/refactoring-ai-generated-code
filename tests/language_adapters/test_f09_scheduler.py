"""Exercise the F09 scheduler with approved CIR, persisted V0, and real asyncio work."""

import asyncio
from hashlib import sha256

import pytest
from conftest import ROOT
from test_f09_gate1 import ACTOR
from test_f09_gate1 import make_approved_store as make_approved_store

from backend.core.schemas.models import Evidence, SourceLocation, Symbol
from backend.core.schemas.validation import ContractViolation
from backend.core.workflow import Mutation, State, Workflow
from backend.refactoring.conflicts import (
    Scheduler,
    Status,
    build_approved_dag,
    build_gate1_dag,
)
from backend.refactoring.context.gate1 import load_approval, load_java_symbols
from backend.validation.test_adapters.java_pilot import FIXED_TEST

TIMEOUT = 10


def java_class(name, expression="x"):
    return (
        f"class {name} {{\n"
        f"  public static int work(int x) {{ return {expression}; }}\n"
        "}\n"
    ).encode()


def numbered_sources(count):
    sources = {f"Job{i}.java": java_class(f"Job{i}") for i in range(count)}
    targets = {f"job{i}": f"Job{i}.java" for i in range(count)}
    return sources, targets


def approved_inputs(store, selection):
    approval = load_approval(
        store,
        actor_id=ACTOR,
        analysis_id=selection.scope.analysis_id,
        selection_id=selection.id,
    )
    java = load_java_symbols(store, approval)
    assert java is not None
    return approval, java


def with_effect_reviews(approval, java):
    """Provide target-bound synthetic review evidence over the real helper's symbols."""
    records = {record.id: record for record in approval.bundle.records}
    locations = {
        record.id: record
        for record in java.records
        if isinstance(record, SourceLocation)
    }
    methods = {
        (locations[symbol.location_id].path, locations[symbol.location_id].start_line): symbol
        for symbol in java.records
        if isinstance(symbol, Symbol) and symbol.name == "work"
    }
    reviews = []
    artifacts = []
    evidence_ids = {}
    for finding_id in approval.selection.selected_finding_ids:
        location = records[records[finding_id].location_ids[0]]
        symbol = methods[location.path, location.start_line]
        proof = next(
            record for record in java.records if record.id == symbol.evidence_ids[0]
        )
        label = "effects-" + finding_id.split(":")[1]
        artifact = {
            "id": f"artifact:{label}",
            "sha256": sha256(label.encode()).hexdigest(),
            "media_type": "application/json",
            "redaction": "NO_SENSITIVE_CONTENT",
        }
        review = Evidence(
            schema_version=proof.schema_version,
            scope=proof.scope,
            subject_sha256=proof.subject_sha256,
            recorded_at=proof.recorded_at,
            id=f"evidence:{label}",
            kind="Evidence",
            producer_kind="HUMAN",
            actor_id="actor:effects-reviewer",
            tool=proof.tool,
            rule_id=None,
            model=None,
            artifact_id=artifact["id"],
            location_ids=[],
            symbol_ids=[symbol.id],
            verification="VERIFIED",
            confidence=proof.confidence,
            redaction=artifact["redaction"],
        )
        reviews.append(review)
        artifacts.append(artifact)
        evidence_ids[finding_id] = review.id
    return type(java).model_validate(
        java.model_dump()
        | {
            "artifacts": [*java.artifacts, *artifacts],
            "records": [*java.records, *reviews],
        }
    ), evidence_ids


def make_plan(store, selection, *, prerequisites=None, max_tokens=100):
    approval, java = approved_inputs(store, selection)
    reviewed_java, effects = with_effect_reviews(approval, java)
    return build_approved_dag(
        approval,
        reviewed_java,
        max_tokens=max_tokens,
        measure_tokens=lambda _: 100,
        effect_evidence_ids=effects,
        prerequisites=prerequisites,
    )


@pytest.mark.asyncio
async def test_six_jobs_overlap_in_disposable_v0_copies_and_seventh_waits(
    make_approved_store,
):
    sources, targets = numbered_sources(7)
    store, selection = make_approved_store(sources, targets)
    plan = make_plan(store, selection)
    again = make_plan(store, selection)
    assert (
        len({job.id for job in plan.jobs})
        == len({job.input_sha256 for job in plan.jobs})
        == 7
    )
    assert [(job.id, job.input_sha256) for job in plan.jobs] == [
        (job.id, job.input_sha256) for job in again.jobs
    ]
    changed_budget = make_plan(store, selection, max_tokens=101)
    assert all(
        job.id == changed.id and job.input_sha256 != changed.input_sha256
        for job, changed in zip(plan.jobs, changed_budget.jobs, strict=True)
    )
    assert all(not job.ordered_after and job.masked_payload for job in plan.jobs)

    entered = asyncio.Event()
    release = asyncio.Event()
    paths = {}
    active = set()
    observed_max = 0
    frozen = (ROOT / FIXED_TEST).read_bytes()

    async def worker(job, path):
        nonlocal observed_max
        assert path not in paths.values()
        paths[job.finding_id] = path
        active.add(job.finding_id)
        observed_max = max(observed_max, len(active))
        try:
            (target,) = job.write_paths
            for source_path, data in sources.items():
                assert (path / source_path).read_bytes() == data
            assert (path / FIXED_TEST).read_bytes() == frozen
            (path / target).write_bytes(b"candidate content")
            if len(active) == 6:
                entered.set()
            await release.wait()
            assert (path / FIXED_TEST).read_bytes() == frozen
            return job.input_sha256
        finally:
            active.remove(job.finding_id)

    scheduler = Scheduler(store, max_parallel=6)
    task = asyncio.create_task(scheduler.run(plan, worker))
    try:
        await asyncio.wait_for(entered.wait(), TIMEOUT)
        assert len(active) == len(paths) == 6
        with pytest.raises(ValueError, match="already scheduled"):
            await scheduler.run(again, worker)
    finally:
        release.set()
        results = await asyncio.wait_for(task, TIMEOUT)
    assert observed_max == 6 and len(paths) == 7
    assert all(result.status == Status.COMPLETED for result in results.values())
    assert all(result.value == result.input_sha256 for result in results.values())
    assert all(not path.exists() for path in paths.values())
    with store.workspace(ACTOR, selection.scope.version_id, "candidate") as original:
        assert original.baseline_sha256 == selection.scope.baseline_sha256
        assert all(
            (original.path / path).read_bytes() == data
            for path, data in sources.items()
        )
        assert (original.path / FIXED_TEST).read_bytes() == frozen


@pytest.mark.asyncio
async def test_shared_file_shared_contract_and_unknown_context_ordering(
    make_approved_store,
):
    sources = {
        "A.java": java_class("A"),
        "B.java": java_class("B", "Shared.work(x)"),
        "C.java": java_class("C", "Shared.work(x)"),
        "D.java": java_class("D", "Math.abs(x)"),
        "E.java": java_class("E"),
        "Shared.java": java_class("Shared"),
    }
    targets = {
        "a": "A.java",
        "b": "B.java",
        "c": "C.java",
        "d": "A.java",
        "e": "D.java",
        "f": "E.java",
    }
    store, selection = make_approved_store(sources, targets)
    plan = make_plan(store, selection)
    a, b, c, d, e, f = (f"finding:{label}" for label in "abcdef")
    jobs = {job.finding_id: job for job in plan.jobs}
    assert jobs[c].ordered_after == (b,)
    assert "B.java" not in jobs[c].read_paths and "C.java" not in jobs[b].read_paths
    assert jobs[d].ordered_after == (a,)
    assert jobs[e].ordered_after == (a, b, c, d)
    assert jobs[f].ordered_after == (e,)
    assert jobs[e].masked_payload is None
    assert all(jobs[identifier].masked_payload for identifier in (a, b, c, d, f))

    entered = {key: asyncio.Event() for key in jobs}
    release = asyncio.Event()
    finished = set()

    async def worker(job, _path):
        key = job.finding_id
        entered[key].set()
        if key in {a, b}:
            await release.wait()
        if key == c:
            assert b in finished
        if key == d:
            assert a in finished
        if key == f:
            assert {a, b, c, d} <= finished
        finished.add(key)

    task = asyncio.create_task(Scheduler(store).run(plan, worker))
    try:
        await asyncio.wait_for(
            asyncio.gather(entered[a].wait(), entered[b].wait()), TIMEOUT
        )
        assert all(not entered[key].is_set() for key in (c, d, e, f))
    finally:
        release.set()
        results = await asyncio.wait_for(task, TIMEOUT)
    assert not entered[e].is_set() and results[e].status == Status.CONTEXT_REQUIRED
    assert all(results[key].status == Status.COMPLETED for key in (a, b, c, d, f))


@pytest.mark.asyncio
async def test_routine_gate1_does_not_dispatch_unreviewed_effects(make_approved_store):
    sources, targets = numbered_sources(2)
    store, selection = make_approved_store(sources, targets)
    plan = build_gate1_dag(
        store,
        actor_id=ACTOR,
        analysis_id=selection.scope.analysis_id,
        selection_id=selection.id,
        max_tokens=100,
        measure_tokens=lambda _: 50,
    )
    assert plan.jobs[1].ordered_after == (plan.jobs[0].finding_id,)

    async def worker(_job, _path):
        pytest.fail("Unreviewed Gate 1 data must never reach the worker")

    results = await Scheduler(store).run(plan, worker)
    assert {outcome.status for outcome in results.values()} == {Status.CONTEXT_REQUIRED}


@pytest.mark.parametrize(
    ("worker_error", "status"),
    [(RuntimeError, Status.FAILED), (asyncio.CancelledError, Status.CANCELLED)],
)
@pytest.mark.asyncio
async def test_cycle_and_unsuccessful_prerequisites(
    make_approved_store, worker_error, status
):
    sources, targets = numbered_sources(3)
    store, selection = make_approved_store(sources, targets)
    first, second, third = selection.selected_finding_ids
    with pytest.raises(ValueError, match="cycle"):
        make_plan(store, selection, prerequisites={second: (first,), first: (second,)})
    with pytest.raises(ContractViolation):
        make_plan(store, selection, prerequisites={second: ("finding:foreign",)})
    plan = make_plan(store, selection, prerequisites={second: (first,)})

    async def worker(job, _path):
        if job.finding_id == first:
            raise worker_error("private worker detail")
        assert job.finding_id == third
        return "completed"

    results = await Scheduler(store).run(plan, worker)
    assert results[first].status == status and results[first].value is None
    assert results[second].status == Status.BLOCKED_BY_PREREQUISITE
    assert results[third].status == Status.COMPLETED


@pytest.mark.asyncio
async def test_run_cancellation_drains_workspace_and_discards_late_value(
    make_approved_store,
):
    sources, targets = numbered_sources(2)
    store, selection = make_approved_store(sources, targets)
    plan = make_plan(store, selection)
    entered = asyncio.Event()
    paths = []

    async def worker(_job, path):
        paths.append(path)
        entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            assert path.is_dir()
            return "late value"

    scheduler = Scheduler(store, max_parallel=1)
    task = asyncio.create_task(scheduler.run(plan, worker))
    await asyncio.wait_for(entered.wait(), TIMEOUT)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, TIMEOUT)
    assert len(paths) == 1 and not paths[0].exists()

    async def retry(job, path):
        assert path not in paths
        return job.input_sha256

    results = await scheduler.run(plan, retry)
    assert len(results) == 2
    assert all(outcome.status == Status.COMPLETED for outcome in results.values())


@pytest.mark.asyncio
async def test_durable_workflow_cancellation_invalidates_buffered_value(
    make_approved_store,
):
    sources, targets = numbered_sources(1)
    store, selection = make_approved_store(sources, targets)
    plan = make_plan(store, selection)
    paths = []

    async def worker(_job, path):
        paths.append(path)
        Workflow(store.engine).transition(
            plan.run_id,
            State.REFACTORING,
            State.USER_CANCELLED,
            Mutation(ACTOR, "cancel-run"),
        )
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            return "late value"

    with pytest.raises(ContractViolation) as exc:
        await asyncio.wait_for(Scheduler(store).run(plan, worker), TIMEOUT)
    assert exc.value.code == "FORBIDDEN_SCOPE"
    assert len(paths) == 1 and not paths[0].exists()
    with pytest.raises(ContractViolation):
        await Scheduler(store).run(plan, worker)
    assert len(paths) == 1


@pytest.mark.parametrize("limit", [0, 7, True, 1.5])
def test_scheduler_rejects_invalid_capacity(limit):
    with pytest.raises(ValueError, match="max_parallel"):
        Scheduler(None, max_parallel=limit)
