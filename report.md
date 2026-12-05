# F09-SCHED #24 delivery report

Cafer Tayyar Kılınç (@caferkilinc), rotation index 1.
Branch `feature/24-f09-sched` starts from canonical `main`
`8e27139a1c8665d20781eb789bfd8f3d7af2964d`, repository ID 1391020028.
The initial worktree was clean and the live GitHub assignment matched the
registry. [Issue #24](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/24)
has native parent #5 and one hard dependency, #23. Its historical body lists
three concurrent jobs. The registry, current SRS and ADR 0007 set the limit at six.

## Prerequisite and previous delivery

[F09-CONTEXT #23](docs/F09-CONTEXT.md) is verified in
[acceptance PR #93](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/93).
[Task PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91)
merged at `12c892c868344cf48f8d65be1c95f561ca457d46` from
`a866c28787b859507dc6a52e9c06acc75755d884`. Required technical checks passed.
The initial dependency audit had a failure and the
[merged-revision recovery audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47164985674/job/144462507599)
passed.

The immediate predecessor [F07B-LOCAL PR #96](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/96)
published head `5447011f1bfe75116f2cbac29ec3858619146367` and merged at
`1e68fd85cb75af5ec8ee490a882b03623e4071e1`. The
[pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/1e68fd85cb75af5ec8ee490a882b03623e4071e1/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/1e68fd85cb75af5ec8ee490a882b03623e4071e1/docs/F07B-LOCAL.md)
record the RTX 4070 benchmark, three incomplete attempts out of 30, and
precision 13/22. PR and main CI passed after the transient Maven Central
HTTP 429. Independent review was requested and no review was submitted before
merge. Separate [acceptance PR #97](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/97)
and its main checks passed at the F09-SCHED baseline. The local security
review queue retains its one-slot policy.

## Scope and acceptance evidence

The [technical report](docs/F09-SCHED.md) describes the Gate 1 entry point,
CIR footprint, task DAG, and async dispatcher in
`backend/refactoring/conflicts/`. The protected scope and two product approval
gates remain in force. The scheduler allocates disposable candidates with the
existing source snapshot API.

| Criterion | Local result |
| --- | --- |
| Six independent jobs run with `max_parallel=6` | PASS. Six real async workers enter their independent V0 copies before release. A seventh waits for a slot and observed peak concurrency is six. |
| Two conflict pairs and an unknown relationship are serialized | PASS. One pair shares a write file and one pair reaches a common public contract. Each pair runs in order. A real unresolved Java call creates a barrier. Its incomplete job returns `CONTEXT_REQUIRED`, and routine Gate 1 also withholds unreviewed work. |
| Cycle rejection and cancellation | PASS. Cycles and foreign prerequisites are rejected before dispatch. Failed or cancelled prerequisites block their dependents and unrelated tasks finish. Caller cancellation and persisted workflow cancellation release workspaces and discard late values. |
| Unique jobs, inputs and workspaces | PASS. Seven jobs have seven input digests and separate paths. Rebuilding the same inputs reproduces the digests. Changing the budget changes them. Candidate writes leave V0 and its frozen test bytes intact. |

## Local verification

Verification used macOS arm64, locked Python 3.13.17 for backend tests, Python
3.14.3 for the governance and pilot scripts, uv 0.13.10, Temurin 21.0.4+7,
checksum-verified Maven 3.9.11 and Node 26.8.2.

| Check | Result |
| --- | --- |
| `python3 -B -m unittest discover -s tests/governance -v` | PASS, 91 tests and zero skips. |
| `python3 scripts/governance/check_docs.py` and `python3 scripts/governance/security_check.py` | PASS on the delivery tree. |
| Backend CI Ruff commands for the scaffold, language adapters and analyzers, plus `backend/refactoring/conflicts` | PASS. An initial combined command applied the explicit config to the scaffold and reported five pre-existing import-order diagnostics. The actual CI commands pass with their respective configurations. |
| `uv run --project backend --locked python -m pytest backend/tests` | PASS, 41 tests and zero skips. The existing Starlette test-client deprecation warning was emitted. |
| Focused F09 scheduler, Gate 1 and context cases using the command in the technical report | PASS, 28 tests including 11 scheduler cases and zero skips. |
| `python3 -B experiments/java-pilot/reproduce.py` and `verify_integrity.py` | PASS, 10 JUnit tests and zero skips. The sealed V0 and fixed-suite manifest digests passed before and after. The protected V0, test fixtures and characterization paths have no changes against the baseline. |
| Other language-adapter and PMD/CPD cases | PASS, 100 tests and zero skips after excluding four scanner-dependent cases. One preliminary run errored during scanner fixture setup because the pinned Linux advisory database was unavailable locally. |
| Pinned Linux x86-64 scanner smoke tests and four scanner-dependent product cases | NOT_RUN locally on macOS arm64. The full backend CI is required on GitHub. |
| `git diff --cached --check` | PASS on the task delivery diff. |

Side-effect evidence in the scheduler tests is synthetic and target-bound. The
worker scheduling, SQLite state, Java CIR and V0 verification are exercised
directly. The scheduler has an in-process dispatcher and a replay-stable job
identity. Multi-process candidate publication and real provider calls belong
to later integration.

## Publication and handoff

[Task PR #98](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/98)
tracks hosted checks and independent review. Final PR and main check outcomes
are pending at delivery. They will be verified on
the real revisions and recorded in the separate acceptance PR. F09-SCHED #24
and its owner remain active pending that acceptance. The next eligible task
and owner are confirmed only from the accepted registry and native graph.
