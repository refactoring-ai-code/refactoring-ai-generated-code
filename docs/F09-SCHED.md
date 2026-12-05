# F09-SCHED conflict DAG and worker scheduling

[F09-SCHED #24](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/24)
implements FR-029 and FR-030 for the source-bound Gate 1 selection and the
cancellation and replay boundary of NFR-06. [ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md)
sets the maximum at six concurrent refactoring jobs.

## Planning

Trusted backend callers use `backend.refactoring.conflicts.build_gate1_dag` to
load the saved Gate 1 approval and analyze its owned V0. The entry point reuses
the [Context Builder](F09-CONTEXT.md) for each selected finding. Trusted callers
that already hold approved inputs and independently reviewed evidence can use
`build_approved_dag`. F04 supplies Java call observations. Routine Gate 1
remains `INCOMPLETE` until the target has independent effect evidence and a
bounded, measured context.

The planner starts from the approved read/write files. It walks the verified
CIR relationships of the declarations in the write scope to find related
files, public signatures and resolved writes through side effects. Shared file
writes, read/write overlap and shared public contracts create ordering edges.
Related files and effect writes affect ordering while the worker receives the
original approved read/write paths. Unresolved links, missing evidence or
incomplete context yield a serialization barrier and `CONTEXT_REQUIRED`.
Complete work can continue across that barrier once preceding jobs finish.

Explicit job prerequisites are limited to the selected findings. The planner
topologically sorts those prerequisites and rejects cycles before execution. It
orients every inferred conflict from an earlier job to a later job in that
order. A serialization edge waits for the earlier job to reach any terminal
state. A prerequisite also requires successful completion.

Each job has an opaque identity bound to the run, selection and finding. A
canonical SHA-256 digest binds that identity to Gate 1 approval, the V0 scope,
context, file identities and digests, scheduling relationships and the masked
payload digest. Context UUIDs and timestamps are excluded so a rebuild from
the same inputs has the same IDs and digests.

## Execution and cancellation

A dispatcher owns one `Scheduler` instance. The instance caps active workers
across its runs and rejects overlapping submissions for the same run. Each
worker invocation starts with a fresh, verified candidate workspace from
`SourceSnapshots.workspace`. The snapshot store verifies V0 again on exit.
The callback returns a candidate value from the workspace. It owns any child
work and must await it before returning or completing cancellation.

The scheduler checks the persisted approval before dispatch and before
returning buffered results. It checks run state before invoking workers and
while waiting. A run that leaves refactoring state cancels active workers and
discards buffered results. Caller cancellation also drains workers and
releases their workspaces. A cancelled or failed prerequisite blocks its
dependents. The dispatcher returns at most one outcome per planned job. Worker
exception text and result values are excluded from its diagnostic representation.

This is an in-process worker boundary. A restart can rebuild the same job IDs
and hashes and start again from V0. Durable candidate publication and provider
execution are later work. The current Redis/RQ state-transition queue retains
its transactional idempotency and pending-job supersession behavior.

## Reproduction

```sh
uv sync --project backend --locked
mvn -B -q -DskipTests -f backend/language_adapters/java/helper/pom.xml package
uv run --project backend --locked ruff check --config backend/pyproject.toml \
  backend/refactoring/conflicts tests/language_adapters
uv run --project backend --locked python -m pytest -c backend/pyproject.toml \
  --rootdir . tests/language_adapters/test_f09_scheduler.py \
  tests/language_adapters/test_f09_gate1.py tests/language_adapters/test_f09_context.py
```

The scheduler cases use real asyncio tasks, SQLite Gate 1 approvals, F04 Java
symbol relationships and verified candidate copies. The reviewed-effect
records and measured token counts are controlled test inputs. Six tasks overlap
while a seventh waits. The suite also covers two conflicting pairs, an
unresolved Java link, absent effect evidence, cycle rejection, failed and
cancelled prerequisites, run cancellation, late results, deterministic job
identity and copy integrity. See the [delivery report](../report.md) for
repository checks and publication evidence.
