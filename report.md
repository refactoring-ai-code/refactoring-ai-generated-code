# F15-HANDIN #37 | Delivery report

**Delivered for review, acceptance pending.** İsmail Çevik (@ismail-cevik),
rotation index 3, İP6, P0. The [task PR #164](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/164)
uses docs/37-f15-handin against main in refactoring-ai-code/refactoring-ai-generated-code
(ID 1391020028). Baseline 897ca0c81618b94f24f98f893c5851bbb74705e3.
The clean Windows clone, API identity, sole assignee, live main and native
blockers matched the registry. The roadmap's historical NOT STARTED row
for #37 was stale. The registry had 33 accepted entries and #37 ASSIGNED.

## Evidence carried forward

Both blockers closed as completed and have trusted records. [#157](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/157)
merged as 1680bc4f51195133fdf192f58c8f1a7e93293bec and [#158](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/158)
accepted #35. F06 executed 137 tests including seven upload-to-ZIP cases
on both head and main, zero skips. After remediation [#160](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/160)
ran 138 on each, zero skips. [Cloud evidence](docs/CLOUD-155.md) remains separate.

Alperen Enes Yaman published feature/36-f15-experiment through
[PR #162](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/162)
from base ab101481e647aab7fab4c33df1aae961d45fb71e to
[head 4b087429730bcc4216b0d4012a794502efd140db](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/4b087429730bcc4216b0d4012a794502efd140db/checks).
The 26-file change covers protocol, freeze, runner, measurements and docs.
Five applicable PR checks and four [main checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/444ee12d063452ef30387800cb73230fcde6068e/checks)
passed. [Merged audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/52879113048)
confirmed both prerequisites at the matching revisions. No submitted review.
Read the pinned [report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/444ee12d063452ef30387800cb73230fcde6068e/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/444ee12d063452ef30387800cb73230fcde6068e/docs/F15-EXPERIMENT.md).
[#163](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/163)
accepted #36. Its main checks passed. The corrected trace replaces invalid
coverage counts without changing the original ledgers.

## #37 criteria and results

| Criterion | Delivery and limits |
|---|---|
| Version and instructions reproduce evidence | [Kit](docs/F15-HANDIN.md) pins inputs and gives archive, offline, API and Linux instructions. [Reader](docs/handin_demo.py) checks original and remediated receipts. Public checks and four offline approval cases reproduced locally. Private generation bytes and original owner downloads unavailable. |
| Implemented versus planned P1 | The kit separates verified P0 from promoted work. No remaining registry item has P1 priority. No general mixed support claim. |
| Public scope | Only the reader, guide, this report, [index](docs/README.md), [status](docs/PROJECT_STATUS.md), [roadmap](docs/DEVELOPMENT_ROADMAP.md) and [README](README.md) Current state. No protected data changes, DOCX, credentials, raw output, private logs or academic submission. |
| Schedule | Target 30–31 December 2026 and reserve 28–31 December have elapsed. Work recorded 1 January 2027, the final due date. No hour, time zone or on-time receipt assumed. The owner has a private checklist. |

## Local checks on the #37 documentation change

See the kit for exact commands, hardware and fingerprints. Windows build 26300,
PowerShell 7.7.0, Git 2.52.0.windows.1. The default python alias failed.
Used installed CPython 3.13.5 via process PATH and isolated uv 0.13.7 with
backend/uv.lock. No Docker or WSL available. No model, cloud or billing calls.

| Check | Outcome |
|---|---|
| python -B docs/handin_demo.py, default and --original | Both exit 0. The negative --zip README.md control returns 1 as required. Matching private ZIP bytes NOT_RUN. |
| unittest discovery in experiments/f15 and experiments/cloud155 | 8 and 1 passed, exit 0 each, no skips. Public record consistency and budget stop only. |
| pytest tests/validation/test_f15_two_jobs.py | 4 passed, 0 skipped, exit 0. Starlette TestClient httpx deprecation warning. Synthetic tool and model responses. |
| unittest discovery in tests/governance | 91 passed, 2 errors, 0 skipped, exit 1 on unchanged main. Normal-user retry outside sandbox reproduced WinError 1314 on file and directory symlink creation in test_audit_regressions. No tests disabled or Windows policy changed. Require Linux CI. |
| check_docs.py, security_check.py, verify_integrity.py | Exit 0 each. Pilot source manifest 1650a915ea6516e52ac27c1a4c98a11d0ddd62155f41ec6a21835b0195311376 (5 files), fixed suite d5f17c053d0e9d6f0e7e6a7b2a51c8039edbb42d8a0b025a46a9193740b63028 (1 file). |
| git diff --check and git diff --cached --check | Exit 0. No edits to code under product paths, CI, inputs, tests, metrics or results. |

A second clean network checkout of the initial PR revision
664333e4f71edaa51ce43a8b72251940e6d927c1 reproduced both reader modes,
8 + 1 record checks and 4 API passes, with no skips or untracked changes.
The same two Windows symlink errors remained, and both diff checks, links,
hygiene and pilot integrity passed. The uv default requested 3.13.17.
Selecting 3.13.5 explicitly removed the version warning and all four cases
passed again. The Linux workflow keeps its own pin. The initial
[PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/664333e4f71edaa51ce43a8b72251940e6d927c1/checks)
passed all five applicable jobs. Independent review was requested from
Yaman-A-E with no submitted review at this update. Check the final revision
separately before merge.

## Closure boundary

Record independent review status, PR checks and actual merge/main checks
on GitHub before acceptance. No acceptance in this task PR. The final task
has no eligible successor. In-memory validation of an unassigned terminal
state with [validate_plan](scripts/governance/gate.py) rejects a null active
task and a null owner. The current schema requires a registered task and
an owner matching the rotation. A supported terminal state requires separate
governance scope before acceptance, closure or any rotation. Do not create
a placeholder task, assign a successor or claim release readiness.

---

# F15-EXPERIMENT #36 — Alperen Enes Yaman

**Current state (F15-EXPERIMENT #36)** — [Paired study](docs/F15-EXPERIMENT.md) completed 108/108 local executions across 18 Python functions. Median speedup was 1.245× with two workers. Most findings concerned missing docstrings. [Cloud validation](docs/CLOUD-155.md) is separate. #37 is conditional on formal acceptance. Earlier entries are historical.

Yaman-A-E, rotation slot 2 under #159, branch feature/36-f15-experiment.
The task started at 1b4f30d55e46da0e7c166b859b0c847de5625cb9.
The [predecessor report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/991fd132ad4aff97ae4e6e1e50c1bb946420b26f/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/991fd132ad4aff97ae4e6e1e50c1bb946420b26f/docs/F15-P0.md)
cover #35. PR #157 merged at 1680bc4f51195133fdf192f58c8f1a7e93293bec,
accepted through #158. Both Docker runs passed 137 tests with no skips.
No submitted review. #8 was accepted through PR #44. Both issues are closed.
See [PR #162](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/162)
for the publication, with hosted checks recorded separately at acceptance.

The frozen runner in experiments/f15, hashes in metrics and run ledgers in
results/f15 preserve failures and unit denominators. All 108 candidates
passed the bounded checks. Selected findings dropped from 20 to zero in
each repetition. The branch proxy increased by one. Original coverage
counters were invalid. A separate hash-verified trace confirmed full
statement coverage of all examples. Eight local research tests passed with
no skips. Commands, timings, queue effects and scope limits are in the
technical report. The final integration base includes [#160](docs/SECURITY-155.md) and [#161](docs/CLOUD-155.md). Linux governance passed 93 tests. No pilot inputs, contracts or historical approval records
were changed. Handoff to ismail-cevik for #37 requires separate acceptance
and verified main checks. No release decision was made.

---

# F15-P0 #35 release assessment

> **F15-P0 update (#156)** — [Local and mixed verification](docs/DECISIONS/0011-local-mixed-delivery.md) requires a single eight-root ZIP and both approvals. [Cloud matrix #155](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/155) remains required before release. Earlier progress entries describe prior runs.

## Current F15-P0 delivery for #35 and #147

[PR #157](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/157)
on fix/35-local-qwen-evidence, integrated by Alperen Enes Yaman (Yaman-A-E)
from 575af668efc79494df8c34b8f75c160b648fbe24 after #156. Rotation 0
remains with cakarburkayy through acceptance. Prerequisites #20, #30, #31
and #34 include the [previous mixed report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/d4b1f3ae6d6390599843e7a40d89a135c5850427/report.md).

- [Local evidence](tests/e2e/f15-p0/local-35.json) covers the seven
  positive language fixtures, two independent Python jobs, masked security
  review and three scanners. Earlier invalid replacements and behavior
  regressions failed validation. The paired retry passed after limiting
  Python context. One cloud smoke request leaves the #155 matrix open.
- Linux Docker pytest on test_f15_inventory.py and test_f15_product.py
  passed 19 tests without skips, including seven rejected regressions.
  Two added replay and dependency tests passed separately. Earlier
  baseline, provider, conflict, method-boundary and per-unit controls
  below remain applicable. The React suite passed 14/14 in Vitest.
- [Mixed evidence](tests/e2e/f15-p0/mixed-35.json) covers two API approvals,
  service reconstruction, all eight components and three edges. Two offline
  runs returned identical ZIP bytes. Only the reviewed Score.tsx differs
  from V0. HTML, PDF and owner history identify the same artifact. A damaged
  report blocked download. See [technical details](docs/F15-P0.md) for OSV
  scope, 17 pre-existing observations and the timestamped ID replay fix.
- The operator installs backend/validation/finalize/mixed_delivery.py for
  the pinned profile. backend/api/mixed_delivery.py exposes the owner routes.
  No generic upload execution or automatic cloud access is enabled.
  Hosted checks and separate acceptance must precede #36. No release claim.

## Historical results before #156

### React response contract and service declarations

The [candidate](frontend/tests/mixed/Score.tsx) uses the frontend lockfile.
Twelve Vitest cases cover status, JSON type, integer range, cancellation
and network failure. An isolated [loopback probe](tests/e2e/f15-p0/boundaries/README.md)
checks both versions against the same Python server. Both render zero.
The original renders a string on invalid input. The candidate settles on
Unavailable. Duplicate JSON keys and repeated cross-root declarations
are rejected before regression validation. Gate 1 also requires an integer
process exit code. A verified receipt with JSON false previously opened
issue selection. Its regression test now requires UNVERIFIED.

This fixture comparison supplies no production approval. The original
eight-root upload still lacks a sealed React runner. Gate 1 persists one
frozen manifest and Gate 2 resolves one profile. The next mixed release
needs a trusted multi-suite record shared by both gates, authenticated
boundary results and owner-bound reports. Live cloud tests remain deferred.

## Seven-root regression for #35 and #147

[The upload probe](tests/validation/test_f15_inventory.py) changes the Python
implementation in a separate seven-root fixture. It reruns all seven languages
against one candidate digest and checks that the original download stays
identical. A missing native edge, altered Java tests or POM, and a mismatched
Java suite must fail. The original eight-root snapshot has an additional
unsealed React component and remains blocked. No live generation, cross-service
approval or final mixed release is claimed.

## Working tree after #148

[Grouped local checks](tests/e2e/f15-p0/grouped-148.json) cover 127 distinct
validation tests including six new cases. The first controller omitted the
sandbox Dockerfile. Three Python cases were unverified. All three passed on
rerun after mounting infrastructure read-only. This combines the base image
with focused working-tree checks. The 59 Windows checks overlap with these
groups. The 55 contract checks passed separately. Node 24.22.2 passed 73 tests
and a production build with a large-chunk warning. Both V0 seals remained intact.

The [original Java diagnostic](tests/validation/f15_original_pilot.py)
reached issue selection with a passing baseline and zero findings.
The UI distinguishes empty analyses from filters. Never insert a finding
or replace the protected pilot digest to claim live model coverage.

Base 83581fcfe0e6616a6040c084289274c99e74713b on fix/35-147-acceptance-evidence.
The [merged Linux check](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/52364404575)
passed 121 cases with zero skips. Changes below are local and have no PR CI yet.
The Java source alias now survives replay. Mixed V0 fails before a single
Java seal can dispatch. Three independent script suites validated a common
derivative, a broken JS change was rejected and the internal ZIP matched
the tested byte inventory. [ADR 0010](docs/DECISIONS/0010-mixed-snapshot-verification.md)
describes the remaining publication boundary.

A local f15_live_local.py run completed in 54.48 seconds with actual Qwen
review, three scanner results and masking. The cloud response in that run
was simulated. [Fixture probes](tests/e2e/f15-p0/boundaries/README.md)
exercised HTTP and ABI failures. Live generation, mixed release authorization
and real two-job provenance remain open. No task rotation or acceptance.

**BLOCKED, acceptance pending.** Burkay Cakar (@cakarburkayy), rotation index 0.
Initial branch feature/35-f15-p0. Correction branch fix/35-f15-patch-jobs. The last accepted product delivery is
[F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137)
with [acceptance #138](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/138).
[Scope PR #143](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/143)
merged at 90e28db159ddafc290c82c38d80927e03a1ab36f. The main Java setup
step failed twice during an Adoptium API outage. The [run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51655947041)
has no passing pilot result for that revision.
[CI fix #144](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/144)
merged at c974512e16224f9895e217b24e9723e72eb2b2bf.
[Governance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51660374298),
[Java](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51660374368)
and [backend](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51660374264)
passed on that main revision. F06 uses the same verified JDK. Its time
budget increased to 35 minutes to allow both native product cases.
See the [task matrix](docs/F15-P0.md) for the product flow, evidence boundary,
manual smoke command and remaining prerequisites.

## Implementation checkpoint

[53fd125](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/53fd1252dd27114c71113f4d73a5d050d53c4502)
connects the approval callback, unit grouping and three-attempt ledger,
bounded provider response, trusted profile reconstruction, candidate and
combined validation, and owner-only unit outcomes. A configuration error
or missing context cannot grant approval. Changes preserve the original
pilot files and frozen suite. Separate Python and Node compiler checks
run in the isolated image. Coverage records are bound to the actual subject.

## Local evidence

Incremental runs used the branch leading to the checkpoint above. The host
was Windows with WSL Ubuntu, Python 3.13.17 and Docker Desktop Linux
29.7.2. The seven-profile image ID was
sha256:f78144843d4b5ae74d49bad355126d62fde26497a410a2336e90111537f3a2c5.
All pytest commands used -c backend/pyproject.toml --rootdir . from the
checkout root unless otherwise noted. Counts overlap across focused runs.

| Command or test selection | Exit | Passed | Skipped |
|---|---:|---:|---:|
| python -m pytest backend/tests .github/scanners/test_smoke.py tests/language_adapters/test_f15_security.py | 0 | 47 | 0 |
| python -m pytest tests/language_adapters | 0 | 185 | 0 |
| python -m pytest tests/validation --ignore=tests/validation/test_f15_product.py | 0 | 100 | 0 |
| Product upload, two approvals, unit counts and archive checks with a synthetic proposal | 0 | 5 | 0 |
| C# and C++ identifier-only range refusal | 0 | 2 | 0 |
| python -B experiments/java-pilot/verify_integrity.py | 0 | 2 inventories | 0 |

The checkpoint's seven product cases passed in one Linux run (zero skips,
283.73 s). Five rejected a regression, then accepted a corrected proposal
from V0. Two stopped before model dispatch. Subsequent work retained the
Java local declaration during refactoring and added owner history counts.
The frontend passed 71 tests and its production build with Node 24.22.2
and npm 11.19.1. npm audit reported critical severity for Vite and high
severity for Monaco Editor and DOMPurify on the existing lock. Dependency
changes require separate review. Local governance passed 91 tests, the
documentation check, repository hygiene and the pinned pilot inventory.

## Native range and reporting follow-up

Roslyn preserves the identifier and supplies the full method span. Clang
binds the function definition to its declaration identity across translation
units. Both updated product cases rejected the regression and reached an
owner-only archive with the corrected proposal (2 passed, 0 skipped in
127.23 s). These replace the two blocked results above. Report rendering
checks the recorded counts against the approval and final archive. Fourteen
reporting tests passed, including malformed unit evidence rejection.
The full rebuild produced Docker image
sha256:74957602b42a3de30b1667f2d844bf5a1a73734531d608b3e46171db89356bcc.

The test-only Java digest and synthetic review metadata remain explicit
limitations. The separate sandbox suite covers broken
baselines, missing tests, individual regressions and combined regression.
The adapter suite includes timeout, signature and independent-unit checks.
The [live Qwen runs](tests/e2e/f15-p0/README.md) include two incomplete
scanner-backed reviews and one completed review with an unconfirmed label.

## Stored upload review

[7274d3e](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/7274d3ecbafaefa37422ce0e0870855a28d205df)
binds scanner evidence to the stored analysis. Seven scanner tests passed.
[Live Python receipts](tests/e2e/f15-p0/qwen-upload.json) include two
rejected worker responses with fabricated references. The default profile
completed with masking, three scanners and an unconfirmed INPUT_VALIDATION
label. The upload-to-ZIP smoke passed in 67.83 s with synthetic patch replies.

## Integration and follow-up on 2026-12-25

[Task PR #142](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/142)
merged bc6dd348c22f3f611b5c683a5522dfbc7bfb301c as b8a7e3879760b50d7b979ae7c3837ce54efee713.
Independent review was requested. No review was submitted at merge.
[PR](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51661303965)
and [main](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51664057147)
each ran 108 sandbox cases including seven product scenarios, zero skipped.
The [original dependency audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51661304061)
passed. An [edit-triggered audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51664049459)
observed a moved main after merge. The [merged revision audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51664496684)
verified the exact base, head and merge. The local C# security comparison
was incomplete in one run. The C# and Go modules passed all 14 tests on
repeat and the complete suite passed 108 tests in 839.84 s. The cause of
the intermittent scanner failure remains unknown.

[PR #145](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/145)
merged at 19e60a14c5e57009c23423dcb76b8c6482298b25, the correction baseline.
[ADR 0009](docs/DECISIONS/0009-patch-job-provenance.md) preserves CIR 1.0.
The worker persists a separate proposal receipt for new callable jobs.
The new proposal builder checks exact Ruff edits, bounded file expressions
and atomic multi-target replies. History rejects invalid selections and
inconsistent outcome counts. See [reproduction and limits](docs/F15-P0.md).

Local contract verification ran 55 checks, zero skips. Schema regeneration
left the legacy exports unchanged. Linux adapter tests passed 190 cases
before the payment response regression test was added. All three Ollama
boundary tests then passed without contacting a model.

## Outstanding acceptance gates

Groq was excluded by the owner. The authorized zero-extra-cost Ollama trial
sent one synthetic Python callable to glm-5.3-flash:cloud via the local
daemon. HTTP 402 ended the trial with TRANSPORT_UNAVAILABLE, pytest exit 1.
No provider patch, accepted candidate or final ZIP resulted from this call.
The worker now disables further dispatch on that provider instance after 402.
A separate operator trial of DeepSeek V4.1 Flash also returned HTTP 402 on its first request. No prompts, credentials or response bodies are stored
in this report.

[Correction PR #146](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/146)
adds a versioned tool bundle, real Ruff F401 replay at candidate validation
and atomic multi-method dispatch. The no-key Python case passed both gates,
ZIP and report assertions in 20.68 s. The stored receipt contained no model
and zero tokens. Run the sandbox command in docs/F15-P0.md with
tests/validation/test_f15_tool.py for that case. Running pytest on
tests/language_adapters/test_f15*.py passed all 29 cases in 3.48 s.
The local frontend check passed 72 tests and the build. An earlier full
local run encountered C# and JavaScript product failures. The focused C#
case passed on repeat. Use the latest CI revision for delivery evidence.

## F15-P0-B technical handoff

Cafer Tayyar Kılınç continues the [#147 subtask](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/147)
on #146. The registered #35 owner and index remain unchanged. Native blockers
#30, #31, #20 and #34 are closed with matching acceptance records.
At head 0190daf4a453666f28e1ab9fade9d6caf1be223e the [F06 job](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51701600125/job/159824194579)
passed 109/109 with zero skips, including seven product cases. It passed the
three cases that failed in the previous local 106/109 run (Java ZIP security,
missing C# skipped count and incomplete C# candidate security). The earlier
106/108 C# and JavaScript incident was separate. No root cause is inferred.

The follow-up changes refactoring dispatch, receipt binding and validation in
both candidate and final workspaces. See [the test boundaries](docs/F15-P0.md).
Local checks on the follow-up working tree based on the head above used
macOS arm64, Python 3.13.17, Temurin 21.0.4 and Maven 3.9.11. All counts below
had zero skips. The locked backend ran pytest backend/tests (41), pytest
tests/language_adapters/test_f15*.py with backend configuration (30), and
tests/contracts/run_checks.py in the contract environment passed 55. The
export check passed. npm run check passed 72 and built the frontend.
python3 -B experiments/java-pilot/reproduce.py passed 10 with five V0 files
and the fixed test seal verified before and after. Governance unittest
discovery passed 91. Compose configuration, Ruff and git diff --check passed.

Local full image build stopped at the x64 .NET restore (exit 133 on ARM).
The macOS host lacks Linux sandbox support. In a Linux ARM worker the
java-python image returned SANDBOX_UNSAFE (exit 30) before baseline tests.
All three test_f15_tool.py cases failed locally. No isolation setting changed.
Use the [current PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/146/checks)
for the new revision. Main CI is pending merge. No new cloud request was made.
Live model corrections and a combined mixed-component archive remain unverified. No release
acceptance, closure or rotation. Continue #35 before activating #36.


### Follow-up to the first #147 CI run

At 7e9c9454dc9d40ac02d3be3a7b5ecb233625aab1 the [Linux run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51754486535/job/159994802541)
passed 110 of 111 tests with zero skips. The Python expression case reached
the owner ZIP. The atomic case stopped before transport. A separate two-method
reproduction measured 6,032 bytes including the provider reserve against the
6,000 limit. The correction sends identical context fields once and keeps
per-target differences ordered. The dispatch test reconstructs both original
contexts. The provider limit is unchanged. Local Docker Desktop exposed
extra network interfaces even with networking disabled, so the Linux guest
correctly refused that local environment. See the PR for the next CI result.

## #147 local verification on 2026-12-27

Cafer Tayyar Kılınç investigated #147 on local/147-evidence from
494e9d19c94362bd637ea64cc82092f54a94a6c4. Burkay owns #35 at rotation 0.
[PR #146](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/146)
head adb0c74dea6a2f3da9ff4b4945b763853faa5ac5 passed ten applicable checks.
The merge passed nine. [PR F06](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51758350589/job/160007395458)
and [main F06](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51761480416/job/160017483790)
each passed 111 tests with zero skips. Review requests were recorded, with zero
submitted reviews. These results predate this local change.

On macOS arm64, CPython 3.13.17 and the locked backend, the following runs
finished with zero failures and zero skips. Counts overlap and are not additive.

| Command or selection | Result |
| --- | --- |
| python -m pytest backend/tests | 41 passed |
| python -m pytest -c backend/pyproject.toml --rootdir . tests/language_adapters/test_f15*.py | 30 passed after provisioning verified Maven 3.9.11 for three setup errors |
| Same pytest configuration, tests/validation/test_{f11_candidates,f11_retry,sandbox_csharp,f14_mix_sandbox,f15_mixed_boundary}.py -k 'not real_' | 29 passed, 13 deselected |
| Python 3.12.14, tests/contracts/run_checks.py and backend.core.schemas.export --check | 55 passed, exports current |
| python -B experiments/java-pilot/reproduce.py and verify_integrity.py | 10 passed, V0 and frozen manifests unchanged |
| Node 24.22.2, npm 11.19.1, npm ci --ignore-scripts and npm run check in frontend | 72 passed, build passed |

The [technical report](docs/F15-P0.md) separates the eight local Clamp checks
from actual product validation. tests/validation/test_f15_product.py collected
seven cases. Compose configuration passed. The initial Colima SSH socket path
exceeded the macOS limit (122 vs less than 104 characters). The Linux follow-up
below resolved the path issue. Full Compose startup and hosted CI for this
local change remain outstanding.
Criteria 4, 5 and 7 remain blocked. No new PR, acceptance, rotation or #36 handoff.

Local governance and integrity checks used python -B -m unittest discover -s
tests/governance (91 passed, zero skips), python -B scripts/governance/check_docs.py,
python -B scripts/governance/security_check.py, python -B experiments/java-pilot/verify_integrity.py
and git diff --check. All passed after moving installed npm dependencies out of
the Markdown scan. The backend and F06 Ruff commands passed with their respective
workflow configurations. No production code or frozen inputs changed.

### #147 interactive client follow-up

On the same local base, the [restricted Qwen Code checks](docs/F15-P0.md)
passed 19/19 (node --test verify.cjs in the isolated operator directory,
zero failures or skips). The network-disabled interactive client made one
dispatch per fault scenario. Its synthetic example had no tools or repository
context in the serialized body. The operator profile is local only. No live
request, product acceptance, new CI, approval or rotation is claimed.

### #147 Linux validation on 2026-12-28

The [Linux environment and commands](docs/F15-P0.md) and
[per-test record](tests/e2e/f15-p0/linux-147.json) refer to the local changes
on 494e9d19c94362bd637ea64cc82092f54a94a6c4. The controller verified 279
transferred inputs with sha256sum -c, then passed Ruff and the V0 and frozen
manifest checks. Reprovision the memory-backed controller tools and advisory
archives before another session.

In the Java combined-regression case, each independent candidate passed all
11 tests with no skips. Their fresh combination built, failed behavior and
was rejected. The original download matched V0. The Python checks covered
the local tool path, grouped E712 observations and expression-only egress.
These cases leave full multi-target approval coverage open. The six negative
mixed-seal cases establish a rejection boundary. Burkay and the authorized
owner still need to decide how to bind all component suites to one archive.

The standard product tests replace groq._post with an in-process function.
The Python atomic and expression tests substitute ollama_cloud._post locally.
The import fix uses no model. None of these functions contacts a provider.
The Java product test pins the in-memory source variant to SHA-256
232a2fe8e08dae19aa4bb2c68b94d56f4143db2e36f73c431da832093c6bb1e2
in the pilot and sandbox modules for this test only. The production seal
is unchanged. The previous six qwen4-max requests remain the only reported
live attempts. The current session made zero new requests.

Fourteen pytest selections covered all 117 collected validation cases.
The final result per ID was 117 passed, zero failed, zero errors and zero
skips. One missing fixture caused an earlier failure, retained in the ledger.
The scanner smoke rerun passed 4/4 separately. All seven synthetic product
flows rejected a regression, validated the correction after test approval
and checked the owner ZIP and report against one solved unit. No hosted
checks ran for these local edits. Acceptance and rotation remain pending.

### #147 two-job approvals on 2026-12-28

On macOS arm64 with Python 3.13.17, the working tree based on
494e9d19c94362bd637ea64cc82092f54a94a6c4 passed all four new
[offline approval cases](docs/F15-P0.md#two-job-approval-checks).
The local F11 fixture now accepts an optional second finding before selection.
No production code, frozen tests or pilot inputs changed.

```sh
python -B -m pytest -c backend/pyproject.toml --rootdir . -p no:cacheprovider -q \
  tests/validation/test_{f11_candidates,f11_retry,f15_mixed_boundary,f15_two_jobs}.py -k 'not real_'
python -B -m pytest -p no:cacheprovider -q backend/tests
```

The focused selection passed 27 cases including the four above. Two Linux
cases were deselected. Backend tests passed 41 cases. Both runs had zero
failures and skips and a Starlette TestClient deprecation warning.
Collection found 121 validation cases. No 121-case execution or new hosted
CI is claimed. The earlier 117-case Linux evidence applies to the prior
working tree only. No new provider calls were made. #35 stays open.

### #147 complete Linux run on 2026-12-28

The [single invocation](tests/e2e/f15-p0/linux-121.json) on local changes to
494e9d19c94362bd637ea64cc82092f54a94a6c4 supersedes the earlier collection-only
status. See [environment and scope](docs/F15-P0.md#full-local-linux-verification-on-28-december-2026).
The F06 Dockerfile cpp target supplied one image for the entire run.

```sh
python -B -m pytest -c backend/pyproject.toml --rootdir . -v -ra --tb=short \
  --junitxml=/tmp/all121.xml tests/validation
```

Exit 0 in 36 minutes 34 seconds. All 121 passed, zero failures, errors or
skips. The Starlette TestClient httpx deprecation warning remains. The Linux
and macOS collection lists agreed. JUnit and pytest output matched by test ID.
The run included eight Java sandbox cases, four real .NET, four real Go,
eight real C++ cases, seven product flows and four two-job cases. These
subsets are included in the total. The earlier Java ZIP and both C# problem
cases passed. Ruff, V0 and frozen test integrity checks passed.

Separately, the initial Semgrep launcher could not resolve libtree-sitter.
Placing the osemgrep hard link beside the pinned core binary fixed library
lookup. The four scanner smoke checks passed. No test thresholds changed.
The local duration exceeded the hosted F06 35-minute job budget on different
hardware. Hosted CI has not run on these changes. The [earlier main job](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51761480416/job/160017483790)
covers the unmodified merge only. No live model calls or billing changes.
