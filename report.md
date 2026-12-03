# F07B-PILOT local evidence report

[F07B-PILOT #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/19)
is assigned to Taha Uğur Toyran (@tahaugurtoyran), rotation index 4. The working
branch is `feature/19-f07b-pilot`, based on verified canonical `main` at
`62f3f9fe8cdc702d7cd0c299d7a86f14e7e565c0` (GitHub repository ID 1391020028).

## Baseline and prerequisite

The native parent is #4. The sole hard prerequisite, F00-PLAN #8, is
VERIFIED_COMPLETE with [delivery PR #44](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/44)
in the [acceptance registry](.github/acceptance.json).

F09-CONTEXT merged in [PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91)
at `12c892c868344cf48f8d65be1c95f561ca457d46`. Its
[pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/12c892c868344cf48f8d65be1c95f561ca457d46/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/12c892c868344cf48f8d65be1c95f561ca457d46/docs/F09-CONTEXT.md)
document the context and Gate 1 changes. The separate
[acceptance PR #93](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/93)
merged at the baseline above. Governance CI and the Java pilot passed on that
merge. The acceptance record preserves the original dependency-audit startup
failure and the successful [recovery audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47164985674/job/144462507599).

## Scope and evidence

The [decision record](docs/DECISIONS/LOCAL_MODEL_PILOT_2026-12-03.md) records
publisher-verified identities, archived loading and the archived 8K and 16K
memory and latency profiles. The [technical report](docs/F07B-PILOT.md) maps
each criterion to the evidence and its limitations. The documentation index,
project status, roadmap and README Current state link the work while retaining
the active assignment and pending acceptance.

Model and runtime revisions are recorded. Loading and inference evidence are
archived. Current target access, binary revalidation, inference, peak RAM and
timeout behaviour remain unverified. The task owner directed this pass to use
existing evidence only. No new model measurement, paid provider call, purchase
or service integration was performed. Product acceptance is pending.

## Repository checks

Verification environment: Windows 11 Pro x64 (build 26300), Python 3.11.9 and
Git 2.56.0.windows.2. The following entries record checks of this documentation
change against the pinned baseline. No benchmark ran.

| Check | Result |
| --- | --- |
| `python -B -m unittest discover -s tests/governance -v` | FAIL (exit 1). 91 tests ran, with 89 passing and two Windows symlink-privilege errors. Both errors match the pinned baseline. |
| `python -B scripts/governance/check_docs.py` | PASS (exit 0). Local documentation links and required artifacts verified. |
| `python -B scripts/governance/security_check.py` | PASS (exit 0). |
| `python -B experiments/java-pilot/verify_integrity.py` | PASS (exit 0). Five immutable V0 files and one frozen test verified. |
| `git diff --check HEAD` and task path and protected-input checks | PASS (exit 0). All seven paths are in task or common delivery scope. README changes are confined to Current state. The temporary index included both new documents. |

The governance errors `test_file_link_not_followed` and
`test_directory_link_not_followed` already occur on the pinned Windows
baseline. Both fail when creating a symbolic link with Windows error 1314.
Both are reported as errors.

## Publication and handoff

The task pull request references #19 and tracks independent review. Hosted
checks are pending for this revision. Live pilot verification, merge and
separate acceptance remain outstanding. The conditional next developer is
Burkay Çakar (@cakarburkayy) after separate acceptance.
