"""Run bounded, isolated candidate work under the current Gate 1 approval."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from sqlalchemy import select

from backend.core.schemas.validation import canonical_sha256, check
from backend.core.workflow import State
from backend.refactoring.context.gate1 import load_approval
from backend.storage.source_snapshots import SnapshotCorrupt, SourceSnapshots
from backend.storage.state_schema import runs

from .dag import Job, TaskDAG

MAX_PARALLEL = 6
_STATE_POLL_SECONDS = 0.5


class Status(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BLOCKED_BY_PREREQUISITE = "BLOCKED_BY_PREREQUISITE"
    CONTEXT_REQUIRED = "CONTEXT_REQUIRED"


@dataclass(frozen=True, slots=True)
class JobResult[T]:
    job_id: str
    input_sha256: str
    status: Status
    value: T | None = field(default=None, repr=False)


type Worker[T] = Callable[[Job, Path], Awaitable[T]]


class WorkerRejected(Exception):
    """A worker rejection that retains a safe result and blocks prerequisites."""

    def __init__(self, value):
        super().__init__("The worker rejected the job.")
        self.value = value


class Scheduler:
    """One event-loop dispatcher. Workers return results from disposable workspaces."""

    def __init__(self, snapshots: SourceSnapshots, *, max_parallel: int = MAX_PARALLEL):
        if type(max_parallel) is not int or not 1 <= max_parallel <= MAX_PARALLEL:
            raise ValueError(f"max_parallel must be an integer from 1 to {MAX_PARALLEL}.")
        self._snapshots = snapshots
        self._capacity = max_parallel
        self._slots = asyncio.Semaphore(max_parallel)
        self._active_runs: set[str] = set()

    def _check_approval(self, plan: TaskDAG) -> None:
        approval = load_approval(
            self._snapshots,
            actor_id=plan.actor_id,
            analysis_id=plan.analysis_id,
            selection_id=plan.selection_id,
        )
        scope = approval.bundle.scope
        check(
            (scope.run_id, scope.version_id, scope.baseline_sha256)
            == (plan.run_id, plan.version_id, plan.baseline_sha256)
            and canonical_sha256(scope.model_dump(mode="json")) == plan.scope_sha256
            and approval.selection.approval_ref == plan.approval_ref
            and approval.selection.fingerprint == plan.selection_fingerprint,
            "STALE_SELECTION",
            "selection_id",
        )

    def _is_refactoring(self, plan: TaskDAG) -> bool:
        with self._snapshots.engine.connect() as db:
            return (
                db.scalar(
                    select(runs.c.state).where(
                        runs.c.id == plan.run_id,
                        runs.c.actor_id == plan.actor_id,
                    )
                )
                == State.REFACTORING
            )

    async def _execute[T](self, plan: TaskDAG, job: Job, worker: Worker[T]) -> JobResult[T]:
        async with self._slots:
            if not self._is_refactoring(plan):
                return JobResult(job.id, job.input_sha256, Status.CANCELLED)
            with self._snapshots.workspace(plan.actor_id, plan.version_id, "candidate") as copy:
                if copy.baseline_sha256 != plan.baseline_sha256:
                    raise SnapshotCorrupt("The candidate workspace does not match Gate 1.")
                try:
                    result = await worker(job, copy.path)
                except WorkerRejected as rejected:
                    return JobResult(job.id, job.input_sha256, Status.FAILED, rejected.value)
                except Exception:
                    # Provider or tool exceptions may contain private workspace data.
                    return JobResult(job.id, job.input_sha256, Status.FAILED)
        # A worker might suppress cancellation while cleaning up. Discard its value.
        task = asyncio.current_task()
        if task is not None and task.cancelling():
            return JobResult(job.id, job.input_sha256, Status.CANCELLED)
        return JobResult(job.id, job.input_sha256, Status.COMPLETED, result)

    async def run[T](self, plan: TaskDAG, worker: Worker[T]) -> dict[str, JobResult[T]]:
        """Return one outcome per finding. Cancelling the run discards its results."""
        if plan.run_id in self._active_runs:
            raise ValueError("This refactoring run is already scheduled.")
        self._active_runs.add(plan.run_id)
        try:
            self._check_approval(plan)
            return await self._run(plan, worker)
        finally:
            self._active_runs.remove(plan.run_id)

    async def _run[T](self, plan: TaskDAG, worker: Worker[T]) -> dict[str, JobResult[T]]:
        pending = list(plan.jobs)
        results: dict[str, JobResult[T]] = {}
        active: dict[asyncio.Task[JobResult[T]], Job] = {}
        async with asyncio.TaskGroup() as group:
            while pending or active:
                for job in pending.copy():
                    if len(active) == self._capacity:
                        break
                    if not all(parent in results for parent in (*job.requires, *job.ordered_after)):
                        continue
                    pending.remove(job)
                    if any(results[parent].status != Status.COMPLETED for parent in job.requires):
                        status = Status.BLOCKED_BY_PREREQUISITE
                    elif job.masked_payload is None:
                        status = Status.CONTEXT_REQUIRED
                    else:
                        active[group.create_task(self._execute(plan, job, worker))] = job
                        continue
                    results[job.finding_id] = JobResult(job.id, job.input_sha256, status)
                if active:
                    done, _ = await asyncio.wait(
                        active,
                        timeout=_STATE_POLL_SECONDS,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if not self._is_refactoring(plan):
                        for task in active:
                            task.cancel()
                        break
                    for task in done:
                        job = active.pop(task)
                        results[job.finding_id] = (
                            JobResult(job.id, job.input_sha256, Status.CANCELLED)
                            if task.cancelled()
                            else task.result()
                        )
                elif pending:
                    raise ValueError("Refactoring task DAG contains invalid predecessors.")

        # A persistent run cancellation or changed approval invalidates buffered values.
        self._check_approval(plan)
        return {job.finding_id: results[job.finding_id] for job in plan.jobs}
