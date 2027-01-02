# Actual project status

**Current state (F15-HANDIN #37)** — All 34 planned tasks are verified and accepted. The [reproducibility kit and demo](F15-HANDIN.md) complete the technical plan. No task or owner is active. Private academic submission and public release remain separate decisions. Earlier entries are historical.

### 2027-01-02 | Final technical acceptance

[PR #164](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/164)
delivered the hand-in kit at 95c74fb2d3e055a8d559e061faa54cda44f4eaef.
The [original dependency audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/53198475317/job/164739895921)
verified both prerequisites. All five applicable PR checks and four main
checks passed. The [full Linux run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/53199722808)
passed 640 tests with zero skips on the task merge, including all seven
product paths and the eight-root ZIP. No independent review was submitted.
[PR #165](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/165)
added the final state. Its [Linux verification](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/53217384080)
passed 648 tests without skips, including 101 governance tests. The last acceptance advances
the rotation index once without assigning a successor. No further task
prompt, private submission or release follows from this record.

### 2027-01-01 | F15-HANDIN #37

[Hand-in notes](F15-HANDIN.md) and the [offline demo](handin_demo.py)
connect the seven-language receipts, eight-root ZIP and corrected study
records to the pinned baseline. Both product gates used test actors.
No new model request, private submission or release. Acceptance requires
a supported final registry state without a new active assignment.

> **F15-P0 update (#156)** — [Local and mixed verification](DECISIONS/0011-local-mixed-delivery.md) requires a single eight-root ZIP and both approvals. [Cloud matrix #155](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/155) remains required before release. Earlier progress entries describe prior runs.

**Local review following #148.** The merged [F06 check](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/52364404575)
passed 121 cases with zero skips. Local review now covers a three-root
archive rehearsal and isolated fixture boundaries. No change to assignment,
acceptance, or release status. [Scope and limits](F15-P0.md).

> **Current-state precedence:** This document contains historical
> project snapshots. Always use the current GitHub main commit,
> `.github/task-plan.json`, `.github/acceptance.json` and
> live issue/PR evidence to determine the current task and owner.
> Burkay Çakar (@cakarburkayy), rotation index 0, owns [F15-P0 #35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35). [F14-CPP #42](F14-CPP.md) is accepted. [F14-PY](F14-PY.md) is accepted after [PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117).
> **2026-12-28 — [Full local Linux run](../tests/e2e/f15-p0/linux-121.json).** All 121 cases passed in one invocation, including the four approval cases. No skips or failures. The run used local changes on 494e9d19c94362bd637ea64cc82092f54a94a6c4. No hosted or live model result for these changes. #35 and #147 remain open.
> **2026-12-28 — [Two-job approvals](F15-P0.md#two-job-approval-checks).** Four offline cases passed for separate and combined choices, including a combined security rejection. Real multi-job product evidence remains open. No new release, live calls or rotation.
> **2026-12-28 — [#147 Linux results](../tests/e2e/f15-p0/linux-147.json).** On the same main base with local test changes, 117 distinct validation cases passed across 14 groups after a fixture transfer correction. Zero final failures or skips. The seven product flows used synthetic replies. No new hosted or live result. #35 remains blocked and #36 is pending.
> **2026-12-27 — [F15-P0 #147](F15-P0.md).** #146 merged at 494e9d19c94362bd637ea64cc82092f54a94a6c4. The seven synthetic product cases passed on main. Cafer's local follow-up reproduced the single-seal rejection at both analysis and profile resolution. Live provider use and a combined release contract remain unresolved. #35 stays open at rotation 0. #36 is pending.

> **2026-12-25 — [#147 technical handoff](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/147).** Cafer Tayyar Kılınç continues [#146](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/146) under the existing #35 assignment. The prior head passed 109 Docker tests. New expression and atomic job cases require their own CI. Two 402 responses and the single-component seal limit leave release BLOCKED. No rotation or #36 activation.

> **2026-12-25 — [F15-P0 correction](F15-P0.md).** #142 and #145 merged. The live Ollama test stopped on HTTP 402. Burkay remains assigned. Real cloud generation and final validation of the additional proposal types are pending.

> **2026-12-24 — [F15-P0 progress](F15-P0.md).** Release is BLOCKED. The worker consumes an owner-bound issue selection and trusted operator review. Seven single-component product paths have synthetic proposal evidence. Roslyn and Clang now return callable ranges. Unit outcomes appear in history, HTML and PDF. No rotation change.
> [F14-MIX](F14-MIX.md) is accepted via [task PR #137](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137), merged at d4b1f3ae6d6390599843e7a40d89a135c5850427.
> **2026-12-20 — governance update, no rotation turn.** [ADR 0008](DECISIONS/0008-method-scoped-patch-generation.md) makes patch generation method-scoped. It also widens the not-started F15-P0 #35 to implement this rule and connect the existing Gate 1 → patch → validation → Gate 2 stages in the product runtime, because only tests call the patch path today. F15-EXPERIMENT #36 reports per-unit outcomes. The rotation, F14-MIX #34 and the 34-task / 69-edge graph are unchanged.
> **2026-12-15 — [F14-GO #41](F14-GO.md) accepted.** [Task PR #129](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/129) passed the final hosted PR and main checks.
> **2026-12-14 — [F14-CS #40](F14-CS.md) accepted.** [Task PR #123](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/123) passed the hosted PR and main checks for C# and the existing languages.
> **2026-12-13 — [F14-JSTS #33](F14-JSTS.md) accepted.** [Task PR #120](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120) passed the hosted PR and main checks, including both real language fixtures and the failure/skip cases.
> F00-PLAN, F00-V0, F01-GOV, F01-ENV, F02-CONTRACT, F02-STATE, F03-INPUT, F08-UI, F04-JAVA, F05-QUALITY, F06-SANDBOX, F06-TESTS, F07A-SCAN, F08-INTEGRATE, F09-CONTEXT, F07B-PILOT, F07B-LOCAL, F09-SCHED, F10-PATCH, F11-VALIDATE, F11-RETRY, F12-REVIEW, F12-FINAL, F13-BASIC, F13-ADV, F14-PY, F14-JSTS, F14-CS, F14-GO, F14-CPP and F14-MIX are accepted (31 of 34).
> F06-SANDBOX / #16 was accepted after [PR #74](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/74) merged at `a45e638`. Its delivery recorded controlled isolation acceptance tests as NOT_RUN.
> F06-TESTS / #17 is accepted after [PR #77](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/77) merged at `0e8ee75f2215e2bc7c6c17eda40736e02f7a69d5`. The Java sandbox acceptance job passed on the PR and main.
> [F07A-SCAN / #18](F07A-SCAN.md) is accepted after [PR #84](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/84) merged at `eab4867ddb4392b1609aa4892120f066fb9bcd6b`.
> **2026-12-02 — [F08-INTEGRATE #22](F08-INTEGRATE.md) accepted.**
> **2026-12-03 — F09-CONTEXT #23 accepted.** The [Context Builder](F09-CONTEXT.md) merged in [PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91). The registry assigns [F07B-PILOT #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/19) to Taha Uğur Toyran (@tahaugurtoyran).
> **2026-12-03 — [F07B-PILOT #19](F07B-PILOT.md) accepted.** A developer-approved exception uses the archived RX 9070 XT 8K and 16K evidence. Live pilot measurement remains NOT_RUN. The registry assigns [F07B-LOCAL #20](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/20) to Burkay Çakar (@cakarburkayy).
> **2026-12-05 — [F07B-LOCAL #20](F07B-LOCAL.md) accepted.** The live 16K benchmark and two-reviewer evaluation are recorded. The registry assigns [F09-SCHED #24](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/24) to Cafer Tayyar Kılınç (@caferkilinc).
> **2026-12-09 — [F13-BASIC #30](F13-BASIC.md) accepted.** [Task PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112) passed hosted PR and actual main checks. The real Java scenario verified evidence-linked before/after values and owner-only access.
> **2026-12-08 — [F12-FINAL #29](F12-FINAL.md) accepted.** [Task PR #108](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/108) passed hosted PR and main checks. A separately pinned Java test input produced a real PMD target. The sandbox and security scanners verified the combined result and owner-only ZIP output. The registry advances to [F13-BASIC #30](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/30) and @Yaman-A-E.
> **2026-12-08 — [F12-REVIEW #28](F12-REVIEW.md) accepted.** [Task PR #106](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/106) passed hosted PR and main checks. The registry advances to F12-FINAL #29 and @caferkilinc.
> **2026-12-08 — [F12-REVIEW #28](F12-REVIEW.md) delivered.** The CIR fixture workspace exposes file diffs, attempt and test evidence, snapshot-bound patch selection and a separate draft export. Hosted verification and separate acceptance are pending.
> **2026-12-05 — [F11-RETRY #27](F11-RETRY.md) accepted.** [PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104) passed PR and main CI. The registry assigns [F12-REVIEW #28](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/28) to Burkay Çakar (@cakarburkayy), rotation index 0.
> **2026-12-05 — [F11-RETRY #27](F11-RETRY.md) delivered.** The worker persists a three-proposal budget, records transport failures and gates exhausted candidates. Hosted verification and separate acceptance are pending.
> **2026-12-05 — [F11-VALIDATE #26](F11-VALIDATE.md) accepted.** [PR #102](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102) passed its final checks and the checks on main. The registry assigns [F11-RETRY #27](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/27) to Taha Uğur Toyran (@tahaugurtoyran), rotation index 4.
> **2026-12-05 — [F11-VALIDATE #26](F11-VALIDATE.md) candidate validation delivered.** Isolated build and frozen regression, target-rule comparison and deterministic security evidence produce independent candidate states. Hosted verification and separate acceptance are pending.
> **2026-12-05 — [F10-PATCH #25](F10-PATCH.md) accepted.** [PR #100](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100) passed its final PR and main checks. [F11-VALIDATE #26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/26) is assigned to İsmail Çevik.
> **2026-12-05 — [F10-PATCH #25](F10-PATCH.md) real provider verified.** The structured-hunk response produced a bounded unified diff that passed scope and Git apply checks. Final hosted checks and separate acceptance are pending.
> **2026-12-05 — [F10-PATCH #25](F10-PATCH.md) initial draft.** The protected patch generator passed its focused tests. The final real Groq response lacked a hunk and failed patch admission. Acceptance remains pending.
> **2026-12-05 — [F09-SCHED #24](F09-SCHED.md) accepted.** The conflict DAG and six-job scheduler passed task PR and main CI. The registry assigns [F10-PATCH #25](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/25) to Alperen Enes Yaman (@Yaman-A-E).
> **2026-12-02 resource update:** [Local AI/Groq readiness evidence](DECISIONS/LOCAL_AI_RESOURCE_READINESS_2026-12-02.md) resolved the resource-only blocks for #19 and #25. #19 is now assigned and #25 remains NOT STARTED. #20 awaits #19 acceptance and #25 awaits #24. [Local context packaging](LOCAL_AI_CONTEXT_PACKAGING.md) is planned for #20.
> PR #38 and #39 were merged; the 34-task / 69-edge graph was
> verified. The Turkish and English SRS v0.4.0 were approved on 2026-10-27 and amended to v0.4.1 by ADR 0007.
> The phase table and dated sections below are historical snapshots in chronological order.
> Historical statements below do not override newer verified
> evidence. Release remains NOT_READY.
>
> **2026-11-25 decision update ([ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md)):** the mandatory local security LLM is
> Qwen3-Coder 30B-A3B (replacing Falcon-Mamba 7B); only this AST/SAST-paired model runs locally and refactoring LLMs run
> with authorized cloud providers. The single-final-approver rule (ADR 0004/0006) is retired; approvals follow the GitHub
> workflow. Up to six verified-independent refactoring jobs may run in parallel (was three).
> Hardware (NVIDIA DGX Spark / GB10) and a USD 100–200 cloud API budget are requested, not yet approved.
> Older snapshots below that mention Falcon-Mamba or Burkay as sole approver are superseded.

Audited 2026-10-22: main `7e068040c3a4fb1a2f32783a4c592dc974324f36`, tree `4cb63e9e40fc88ae19cd83eadc538f951601b123`. Ten September commits and eight Markdown files are preserved. There is no application package, executable product test suite, measured refactoring experiment or deployed model in that base.

| Phase | Actual state | Evidence / next acceptance |
|---|---|---|
| F00 | IN PROGRESS — planning/scaffold only | [#8](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/8), [#9](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/9) |
| F01 | IN PROGRESS — planning/scaffold only | [#1](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/1), [#10](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/10) |
| F02 | NOT STARTED | [#11](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/11), [#12](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/12) |
| F03 | NOT STARTED | [#13](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/13) |
| F04 | NOT STARTED | [#14](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/14) |
| F05 | NOT STARTED | [#15](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/15) |
| F06 | NOT STARTED | [#16](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/16), [#17](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/17) |
| F07A | NOT STARTED | [#18](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/18) |
| F07B | BLOCKED — first-delivery mandatory; actual Qwen3-Coder 30B-A3B hardware/runtime UNKNOWN (ADR 0007) | #19, #20 |
| F08 | NOT STARTED | [#21](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/21), [#22](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/22) |
| F09 | NOT STARTED | [#23](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/23), [#24](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/24) |
| F10 | BLOCKED — resource evidence required | [#25](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/25) |
| F11 | NOT STARTED | [#26](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/26), [#27](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/27) |
| F12 | NOT STARTED | [#28](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/28), [#29](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/29) |
| F13 | NOT STARTED — mandatory first-delivery HTML/PDF/history | #30, #31 |
| F14 | NOT STARTED — first-delivery mandatory Python and JS/TS adapters | #32, #33, #34 |
| F15 | NOT STARTED | [#35](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/35), [#36](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/36), [#37](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/37) |

Implementation/validation is assessed from actual merged code, reproducible checks and evidence. Open tasks are not Done. Graphical boards may use Backlog/Ready/Blocked for scheduling; that does not claim implementation. Governance test success is not Java/Python/JS behavior preservation. Twelve closed GitHub issues do not equal twelve scientific refactoring experiment tasks.

Research protocol targets (not measured results): at least 12 frozen refactoring tasks, failure-inclusive denominators, three sequential/parallel repeats per condition, target finding reduction threshold assessed from real data, and 30 labelled Local AI examples if resources permit. No success rate, speedup or model security guarantee is claimed.


## Project Genesis v2.0 authority snapshot — 2026-10-26

| State field | Value | Evidence/condition |
|---|---|---|
| Accepted integration branch | `main` | Explicit project-owner decision 2026-10-26 |
| Initial owner | Burkay (@cakarburkayy) | No accepted Genesis handoff |
| Conditional next owner | Cafer (@caferkilinc) | Only after an accepted, published Burkay task |
| Active initial candidate | `F00-PLAN` / issue #8 | Requires existing PR #38 bootstrap and SRS approval reconciliation before implementation |
| Confirmed Genesis handoff | UNKNOWN / NONE | Do not infer handoff from PR #38 |
| PR #38 | OPEN / REVIEW_REQUIRED | Independent reviewer and explicit owner merge permission needed |
| SRS | TR v0.4 / EN v0.4 — OWNER APPROVED (2026-10-27) | 62 FR and 17 NFR per language; product implementation pending |
| Current Genesis governance | MIGRATION IN PROGRESS | Fixed legacy issue assignees not yet safely removed |
| Mandatory first delivery | ALL original tasks P0, including #19 #20 #31 #32 #33 #34 | Explicit scope promotion |
| Local AI and paid provider | BLOCKED (resource access UNKNOWN) | GPU/model/runtime and API policy evidence outstanding |
| Release readiness | NOT_READY | No running app/full test evidence on accepted main |

Do not mark `report.md` or main merged publication complete from this draft migration branch. Git revisions and actual product tests must be re-inspected at each handoff.

## 2026-10-27 scope extension — approved scope, unverified implementation

- **Owner decision:** Java, Python, JavaScript, TypeScript, C#, Go, C++ and Falcon-Mamba 7B all mandatory first-delivery P0; no adapter implemented merely by updating SRS/tasks.
- Three newly created unassigned GitHub issues: C# [#40](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/40), Go [#41](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/41), C++ [#42](https://github.com/caferkilinc/refactoring-ai-generated-code/issues/42). Old 31 technical issues retained.
- Registry: **34 planned tasks / 69 expected edges**. GitHub native: prior **54 predecessor edges**; newly required #40/#41/#42 sub-issues/blocked_by and #34/#35 links **NOT YET SYNCHRONIZED**. This is a real governance blocker. Do not mark F14 or F15 ready.
- SRS v0.4.0 TR+EN: **62 P0 functional and 17 P0 nonfunctional requirements** in each. Final dual-language owner acceptance remains outstanding.
- **PR #38:** OPEN, NOT MERGED. Burkay is technical implementation lead and audit coordinator under latest owner clarification; PR author remains Cafer according to GitHub. Independent review must be by a contributor-independent reviewer. **Separate explicit merge permission NOT_GRANTED.**
- **Rotation unchanged:** initial Burkay → Cafer → Alperen Enes Yaman → İsmail → Taha Uğur Toyran; zero accepted Genesis handoffs. Release status NOT_READY, new .NET/Go/C++/Falcon-Mamba resources UNKNOWN; dates need critical-path reforecast.

## Approved seven-language expansion — 2026-10-27

New mandatory P0 tasks: C# / Roslyn (#40 / F14-CS), Go (#41 / F14-GO) and C++ / Clang (#42 / F14-CPP). Original 31 issue records and 54 native GitHub prerequisite links have not been removed. Planned registry: 34 tasks / 69 edges; **new native parent/blocked-by links are PENDING_SAFE_SYNC and NOT independently verified**. All seven adapters plus Falcon-Mamba 7B, HTML/PDF/history and secure combined patch verification block first-delivery acceptance until evidence exists.

SRS v0.4 TR/EN review drafts have 62 FR + 17 NFR each; no final owner sign-off yet. PR #38 and stacked PR #39 must not merge without the applicable current-head independent checks and **separate owner merge approval for PR #38**. No confirmed Genesis implementation handoff: initial owner Burkay, conditional successor Cafer. Previous parallel schedule estimates cannot establish feasibility of the expanded serial scope.

## 2026-10-27 read-only GitHub evidence reconciliation

**Repo implementation baseline:** Direct inspection of the `main` Git tree (`7e068040c3a4fb1a2f32783a4c592dc974324f36`) found eight tracked source/documentation files, no `backend/` or `frontend/` code, and no executable product build. Governance CI on the stacked migration PR does not establish product functionality.

**Issue DAG verification:** Read-only GitHub REST `GET /issues/{id}/dependencies/blocked_by` checked all 34 registered technical issues against `.github/task-plan.json`. The 31 historical issue identities and all **54 original prerequisite links match** the current live records. New plan links are entirely missing (15 of 15): #40/#41/#42 each require #11/#16/#26 (9), #34 requires #40/#41/#42 (3), and #35 requires #31/#20/#34 (3). New #40–#42 issue parent endpoints return 404 (no native parent); all three must become subissues of epic #7. The proposed 69-edge DAG remains **PENDING_SAFE_SYNC**, not VERIFIED.

**PR review evidence:** GitHub PR reviews list for both PR #38 and PR #39 returned zero formal reviews at audit time. The owner reported the reviews/requirements approved in chat on 2026-10-27; external inspection evidence was not attached. Requests were placed to @ismail-cevik for PR #38 and @tahaugurtoyran for PR #39. A request is not an APPROVED review. PR #38 head `5dbb46bb13a2fbff52a6ef5579165596a09a6a84` had passing governance/documentation/security jobs, with dependency-gate-preview SKIPPED; a separate explicit owner *merge command* is still needed.

**Next safe action:** Obtain GitHub-recorded independent current-head reviews, resolve any findings, and request the distinct owner merge authorization for PR #38; after safe governance integration, reconcile the stacked PR #39 with `main`, complete required checks and review, then run the native issue sync with a post-write read-only audit. The first Genesis owner Burkay does not execute production implementation before the required governance gates.

## Final planning authorization — 2026-10-27 (supersedes older draft references)

**Owner:** Burkay Çakar, sole final approver. **Both SRS v0.4 translations and the 34-task/69-edge dependency-aware roadmap were approved**, and PR #38 was merged into `main` at `5754ed6eeaeef0cce9bc46264c8baeddfb62f88c`. PR #39 was independently prepared and retargeted to `main`; this status snapshot is from before its merge. Other team members' formal approval is NOT required. Valid future PR owner approvals must refer to the actual head commit, and CI/security and verified native dependencies are still mandatory.

**Graph:** 54 original prerequisite links independently match live GitHub; 15 additional native edges and 3 parent links are absent until after guarded sync. Planned graph static validation: 34 tasks, 69 edges, no dependency cycles or unknown dependencies. The serialized planning estimate totals 436–666 person-hours (not yet actual or feasible by deadline). F00-PLAN (#8) is the active future first developer turn for Burkay; no Genesis handoff occurred. **Release: NOT_READY**, no application backend/frontend code or real seven-language Falcon-Mamba E2E on accepted main.


## 2026-10-27 FINAL PLANNING BASELINE — OWNER APPROVED, REPOSITORY VERIFIED

**Authority:** Burkay Çakar (@cakarburkayy) is sole required final project approver. Peer review requests are optional; future PR approval uses authenticated GitHub comment `GENESIS-OWNER-APPROVED: <CURRENT_HEAD_SHA>` plus actual applicable CI/functional tests. Both TR/EN SRS v0.4 (62 FR + 17 NFR each) and the full seven-language mandatory P0 scope are approved.

**Merged governance history:** PR #38 main merge `5754ed6eeaeef0cce9bc46264c8baeddfb62f88c`; PR #39 main merge `5c297836b9ec70112e7b662eac05ec966543a134`. Both were pre-Genesis policy/SRS work; **no Genesis developer handoff or rotation step has been accepted**.

**Final dependency evidence:** all 34 technical tasks and 69 directed hard-prerequisite edges form a cycle-free graph (31 original issues/54 original native dependencies preserved). Native parent and blocked-by links have been synchronized and checked by GitHub Actions "Issue graph sync" run **#40518968864**, attempt **2**, status **SUCCESS**, head `5c297836b9ec70112e7b662eac05ec966543a134`. The first attempt synchronized the new links but correctly rejected stale #34–#37 date metadata; those issue bodies and six previously P1 mandatory priority labels/bodies were corrected, then the single rerun passed. Earlier notes describing `PENDING_SAFE_SYNC` represent committed **pre-sync snapshots**, not the now observed live state.

**Remaining operational transition:** existing historic fixed issue assignees / primary-support-reviewer description lines have NOT been globally cleared. Do not treat them as task authorization. The existing safe migration script remains available; perform one owner-authorized dry-run and controlled cleanup before relying on native issue assignee fields. Do not claim assignment cleanup occurred. The single active planned first turn is **Burkay / F00-PLAN / issue #8**, with Cafer only a conditional next owner after verified and accepted handoff.

**Application code baseline:** Read-only GitHub tree inspection of main merge commit `5c297836b9ec70112e7b662eac05ec966543a134` found **53 tracked files; no backend/, frontend/ or tests/e2e/ directories**. All seven real language adapters, real Falcon-Mamba service, sandboxed product workflows and release verification are **NOT_STARTED/NOT_VERIFIED**, not production-ready. The 34-task planning effort range **436–666 person-hours** is a historical estimate, not committed capacity or a proven 2027-01-01 forecast.

**Final phase classification:** Requirements / architecture / planning governance: **OWNER_APPROVED**. Native issue dependency graph: **VERIFIED**. Production implementation: **NOT_STARTED**. Release: **NOT_READY**. The next step is a separately authorized, single Burkay Codex task contract derived from the current main HEAD and live task preflight; it has intentionally NOT been generated during planning sign-off.

## F00-PLAN local research baseline — 2026-11-02

Burkay's authorized F00-PLAN (#8) task uses main baseline `67233482f2d10462933328c4b162d150bb4b0993`
on local branch `docs/8-freeze-evidence-protocol`. The [research protocol](DECISIONS/0005-f00-research-baseline.md)
defines selection/freeze, immutable V0/tests, failure-inclusive quality/behavior
measurement and three matched sequential/parallel repetitions. Dataset **NOT_FROZEN**,
pilot/application **NOT_STARTED**, research **NOT_RUN**; all seven languages and real
Falcon-Mamba remain mandatory P0. Local check/acceptance outcomes are in [report.md](../report.md).

Course approval: Burkay reports Hakan Çağlar's verbal approval on 2026-10-28 and
explicitly accepts it for AC-09; this is **REPORTED**, not independently documented.
Alperen Enes Yaman and Taha Uğur Toyran are owner-reported GPU/API resource contacts;
actual hardware/runtime/API/budget/consent access remains **UNKNOWN** and relevant
later execution gates remain blocked. No new technical dependency or owner assignment
is created. Burkay authorized commit/push and owner approval for F00-PLAN on
2026-11-02. Publication evidence is recorded in [report.md](../report.md) and the
final chat delivery receipt. Merge and orchestrator acceptance remain separate;
Burkay remains current owner, Cafer is conditional on accepted handoff, and release
is **NOT_READY**. F00-V0 has not started; F00-PLAN is not the whole F00 milestone.

**Required at every subsequent task handoff:** deliver the actual report in chat
via a commit-pinned link/accessible artifact together with the full verified SHA,
commit link, real check/PR results and remaining blockers. A filename alone is
insufficient. See [ADR 0005 section 8](DECISIONS/0005-f00-research-baseline.md).

## F00-PLAN accepted handoff and Cafer task assignment — 2026-11-02

**Decision:** ACCEPTED; explicit project-owner authorization, verified PR #44 current-head approval (`a281caec295487b78371bac1e106cb378fa64bba`), successful Governance CI run [41515819414](https://github.com/caferkilinc/refactoring-ai-generated-code/actions/runs/41515819414), successful dependency/merge-readiness run [41515952397](https://github.com/caferkilinc/refactoring-ai-generated-code/actions/runs/41515952397), merge to `main` at [`ac321cb43fdea3f6b64bb1631de8daca8cf1d229`](https://github.com/caferkilinc/refactoring-ai-generated-code/commit/ac321cb43fdea3f6b64bb1631de8daca8cf1d229), and GitHub Issue #8 closed as completed. This is **one** accepted handoff; key `F00-PLAN:a281caec295487b78371bac1e106cb378fa64bba` must not advance rotation again. [Full commit-pinned report](https://github.com/caferkilinc/refactoring-ai-generated-code/blob/a281caec295487b78371bac1e106cb378fa64bba/report.md).

**Next current owner:** Cafer (`@caferkilinc`), current assigned task **F00-V0 / #9**. Conditional next owner if accepted: Alperen Enes Yaman (`@Yaman-A-E`). Do not mark Cafer's work complete before tests, Burkay current-HEAD approval, merge and accepted report. Verified F00-PLAN protocol does **not** mean the F00 Java pilot, frozen experimental dataset, production software or end-to-end tests exist. Dataset `NOT_FROZEN`, pilot `NOT_STARTED`, study `NOT_RUN`, release `NOT_READY`. Academic verbal course approval remains **REPORTED** evidence accepted for the F00-PLAN task only; GPU/provider/toolchain access remains UNKNOWN.

## F00-V0 local Java pilot — 2026-11-03

Cafer's authorized task uses main `aa7d2c810a3c19dbc92bd6efa69c517a598dde7e`
on `feature/9-java-v0-pilot`. The [pilot and reproduction instructions](../experiments/java-pilot/README.md)
provide one AI-generated in-memory inventory/order implementation, Java 21,
Maven 3.9.11, ten external JUnit 5 regressions, genuine prompt/attempt evidence
and distinct source/test SHA-256 manifests. Initial build and a clean temporary
derivative each passed ten tests; local JAR bytes matched. Integrity rejection
probes and a deliberate stock-update regression were tested only in disposable
derivatives; original source and tests remain unchanged.

State: **IMPLEMENTED_LOCALLY / VERIFIED_LOCALLY / PENDING_PUBLICATION**.
`pilot-checks` is authored but hosted execution is **NOT_RUN**. Exact serving
model ID/revision/settings are UNKNOWN because this Codex session does not expose
them. Local artifact seal is pending Burkay acceptance; dataset **NOT_FROZEN**,
research **NOT_RUN**, platform and release **NOT_READY**. No owner approval,
commit/push, PR, merge, Issue #9 completion or accepted handoff is claimed.
Registry and rotation are unchanged: active Cafer, index 1, Alperen conditional.
See [latest task report](../report.md) for acceptance and remaining human actions.

## F00-V0 publication and observed hosted verification — 2026-11-03

Cafer explicitly authorized commit/push/PR. [PR #45](https://github.com/caferkilinc/refactoring-ai-generated-code/pull/45)
is OPEN, targeting main. Published implementation SHA is
`5ad4c27f591e86c6b81cc140214eff75c7d65922`; a pilot-workflow-only Java version
format correction was published at `eae5d891e926ec12b87375023f33b813cc1c64a2`.
The first pilot run failed at setup-java before tests; the offered normalized
Temurin version fixed it without altering original V0, POM, provenance or tests.
At the corrected revision, [pilot-checks](https://github.com/caferkilinc/refactoring-ai-generated-code/actions/runs/41687880387)
passed ten real JUnit tests and integrity checks on Ubuntu;
[governance](https://github.com/caferkilinc/refactoring-ai-generated-code/actions/runs/41687880397)
passed all three required jobs. [Dependency gate](https://github.com/caferkilinc/refactoring-ai-generated-code/actions/runs/41687877219)
passed dependency-gate but failed merge-readiness for missing current Burkay
approval. SKIPPED preview is not PASS. See [publication evidence](../experiments/java-pilot/evidence/publication-checks.json).

Earlier PENDING_PUBLICATION/NOT_RUN statements are local-stage snapshots.
This later report/evidence revision requires fresh final-HEAD checks delivered
in the final chat receipt. No merge, Issue #9 closure, owner approval, task
acceptance or rotation advancement occurred. Dataset NOT_FROZEN, research
NOT_RUN and release NOT_READY. Alperen remains conditional.

## F00-V0 accepted and assigned onward — 2026-11-04

**ACCEPTED:** F00-V0 / Issue #9, source
`d923134da4f9f5a2ab55a5f51fbf9415ff717262`, PR #45 merged at
`fdd573286834fe15c1ac1c0d51db4ed9b0015db7`. Actual delegated Cafer approval
is permitted only for that revision by ADR 0006; no Burkay GitHub identity
was fabricated. Both PR dependency/readiness jobs passed (run 41688380131,
attempt 3). Merge-main pilot run 41731529368 passed ten JUnit tests and
integrity; governance run 41731529429 passed 111 tests and documentation/security
checks. Source/test manifest bytes remain unchanged. Exact model metadata
limitations remain disclosed and the whole dataset is NOT_FROZEN.

Cafer explicitly authorized formal closeout here and selected Alperen /
F02-CONTRACT #11. Trusted acceptance #9 and issue completed state are part of
this administrative closeout. Rotation is consumed exactly once: index 1 → 2,
key `F00-V0:d923134da4f9f5a2ab55a5f51fbf9415ff717262`. Active owner is
`Yaman-A-E`, active task F02-CONTRACT; handoff_confirmed=false belongs to
that new unexecuted task. Conditional next owner is `ismail-cevik`.

[Next-developer preparation prompt](handoffs/F00-V0-to-F02-CONTRACT.md) is ready.
No next-task code, contract-check workflow, adapter or environment was built.
F02-CONTRACT's sole hard prerequisite remains accepted #8; #9 is continuity
evidence, not a new dependency. Research NOT_RUN and release NOT_READY.
Older pending/owner-only/current-Cafer snapshots above remain historical.


## 2026-11-05 — F02-CONTRACT accepted

F02-CONTRACT is **VERIFIED_COMPLETE** and [Issue #11](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/11)
is closed as completed. [PR #52](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/52) merged at
[176de7ed5d77cc2571a73ce55c32b4121e70bf7e](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/176de7ed5d77cc2571a73ce55c32b4121e70bf7e).
The accepted revision delivers the versioned CIR and LanguageAdapter contracts,
JSON Schema and OpenAPI, separate behavior and quality outcomes, selection and
patch models, and documented consumer expectations. The contract checks passed
on the [PR revision](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/41915990128) and
[merge revision](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/41916594761).
The frozen pilot was verified. Runtime adapters and the API server are outside
this acceptance.

At the time of F02-CONTRACT acceptance, [F01-ENV / #10](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/10)
remained pending because its hard prerequisite
[F01-GOV / #1](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/1) was open. The task registry retained rotation
index 2 and the last assignment entry for Alperen until the handoff below.


## 2026-11-05 — F01-GOV accepted and F01-ENV assigned

The project owner, cakarburkayy, closed [F01-GOV / #1](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/1) as
completed. [PR #38](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/38) is the primary acceptance evidence. Its
technical CI passed and its merge is in main. The original eight files and
their history were retained. The setup report documents Project access and
limitations, and the governance suite covers success and rejection cases.
[PR #51](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/51) documents the current GitHub workflow. Both PRs show
review requests. GitHub records no submitted independent review on either PR.

[F01-ENV / #10](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/10) is assigned to Ismail (@ismail-cevik) at
rotation index 3. Its sole native prerequisite is the completed #1.
[F02-CONTRACT acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/53) is already recorded. Its original
merge and accepted PR head supply the handoff references. F01-ENV
implementation begins under #10.

## 2026-11-08 — F01-ENV implemented and verified locally

[F01-ENV / #10](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/10)
was implemented on `feature/10-f01-env` from main revision
`9c50f649c2bcacfa700429b7ab7c97716b4d1475`. The implementation adds pinned
Python 3.13.17 and Node.js 24.22.2 application scaffolds, reproducible Python
and npm lockfiles, FastAPI liveness/readiness endpoints backed by bounded
SQLite and Redis probes, a minimal React/Vite shell, a hardened local Compose
stack, and hosted backend, frontend, and integration workflows.

Local verification passed: the Python lock is current, Ruff is clean, all seven
backend tests pass, the frontend test passes, and the production frontend build
passes. Docker/Compose validation and hosted application CI remain pending
because Docker is not installed on the development host and the branch has not
yet been published. Issue #10 therefore remains open and the task state is
**VERIFIED_LOCALLY / PENDING_PUBLICATION**, not accepted or release-ready. No
untrusted uploaded code is executed by this scaffold, and it does not claim to
provide the later sandbox execution subsystem.

### Local continuation — 8 November 2026

The initial scaffold commit `38edd57af17f1a480f7f075c7eb1b85225ac8ad7` was
pushed to `feature/10-f01-env`; its first PR creation attempt did not complete.
Subsequent work fixes SQLite
write-readiness and connection cleanup, bounds Redis ping and cleanup, runs
the two readiness probes concurrently, and restricts Docker build inputs.
Thirteen backend tests pass locally, including read-only/corrupt storage,
preserved database contents, closed handles, and stalled Redis operations.
Docker, hosted CI, and native macOS verification remain pending. Task
acceptance and the next-task handoff require a reviewed and merged PR.


## 2026-11-14 — F01-ENV accepted and F08-UI assigned to Taha

[F01-ENV / #10](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/10) is **VERIFIED_COMPLETE**.
[PR #55](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/55), authored by Ismail,
merged to main at [908a52849da0c9f8333c18da28b5f50edf110fd9](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/908a52849da0c9f8333c18da28b5f50edf110fd9).
The accepted source head is `2d1af7a978d4e975bef90b2e29de43b4434e7997`; Issue #10 is closed as completed.
The task's prerequisite F01-GOV / #1 was already accepted.

GitHub Actions checks passed for the exact PR head and merge revision:
governance-tests, documentation-checks, security-checks, backend-checks,
frontend-checks, pilot-checks and application-stack-checks. In particular,
the [PR stack run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/42484953693)
and [main stack run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/43614665180)
passed. The [setup report](SETUP_REPORT.md) records the toolchains, local
verification and remaining platform limits. Native M3/macOS execution is not
claimed verified; hosted Linux checks and the documented cross-platform
commands are distinct evidence. No submitted formal GitHub review for PR #55
was returned during this handoff inspection; successful checks and merge are
not represented as an independent review.

Authenticated developer `tahaugurtoyran` explicitly requested this formal
acceptance and handoff in the task chat on 2026-11-14. The acceptance registry
records #10 with its exact PR head, merge CI revision and evidence links.
Rotation advances once from index 3 (Ismail) to index 4 (Taha), using continuity
key `F01-ENV:2d1af7a978d4e975bef90b2e29de43b4434e7997`. Historical acceptances and all
34 tasks / 69 dependency edges remain intact. This administrative maintenance
does not consume another product turn.

The selected active assignment is **Taha (@tahaugurtoyran), F08-UI / #21**:
build the first approval UI against approved API fixtures. Issue #21 is open
and assigned to Taha; its native prerequisites #11 / F02-CONTRACT and
#10 / F01-ENV are both completed and accepted. The task remains **ASSIGNED**,
with implementation **NOT_STARTED**, not completed or accepted.
`handoff_confirmed=false` refers to this new task. The conditional next owner
after F08-UI acceptance is Burkay (@cakarburkayy).

Allowed scope remains `frontend/`, related `tests/` and related `docs/`.
Required task checks remain governance-tests, documentation-checks,
security-checks and frontend-checks, with applicable application-stack checks
and native branch protection also required. The UI must use approved CIR 1.0.0
and OpenAPI fixtures, correctly highlight file/source ranges including duplicate
locations, permit only eligible QUALITY_REFACTOR selections, disable ineligible
findings, clearly label fixture mode, and test normal, disabled, duplicate and
error states. Backend/state-machine, analysis, sandbox and Local AI work are
outside this task. SRS, architecture, contracts, immutable V0 and frozen inputs
are unchanged. This handoff implements no UI; research is NOT_RUN and release
remains NOT_READY.


## 2026-11-14 — F08-UI implemented against approved fixtures

Taha (@tahaugurtoyran) prepared [F08-UI / #21](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/21)
on `feature/21-f08-ui`, based on canonical main
`cf6a3b6c13a46ff1dea0cdf8426a3fd60f3ac234`. The Issue Explorer supplies category
and source-path filters, explicit fixture labeling, disabled/ineligible findings,
independent duplicate locations and a read-only Monaco source view. Source hashes
and CIR scalar-to-UTF-16 coordinate conversion preserve the approved source-byte
binding, including tabs, astral Unicode and CRLF. Unresolved or mismatched locations
are not guessed. Only eligible, open QUALITY_REFACTOR findings with passing
baseline and independent evidence can enter the local choice preview.

The approved CIR/OpenAPI and example fixtures remain unchanged. Consumer types and
byte-identical schema/fixture copies are generated and checked against their
canonical sources. Additional UI coverage cases are clearly identified as
synthetic derivatives. The preview does not persist an IssueSelection, authenticate
an approval or call a backend. F08-INTEGRATE and all analysis/provider/sandbox/model
work remain outside this task.

Local frontend verification with pinned Node 24.22.2/npm 11.19.1 passed the locked
scripts-disabled install, all 47 tests, TypeScript/Vite build and `npm run check`.
The npm dependency audit reported zero known vulnerabilities after pinning the
patched DOMPurify dependency. Real production-preview inspection verified Monaco
loading and read-only behavior, duplicate navigation, preview/error recovery and
desktop/mobile layout without horizontal overflow. The lazy Monaco chunk retains
Vite's size warning; native macOS/M3 and live API integration remain unverified.
See the [frontend guide](../frontend/README.md) for commands, fixture provenance
and boundary details.

Review the task PR's actual revision-specific hosted governance, documentation,
security, frontend, pilot and application-stack results before integration.
The Windows host's existing symlink privilege limitation is not waived; hosted
Ubuntu governance CI remains the complete-suite authority. No SRS, architecture,
contract, frozen V0/test input, task graph or rotation record changed. The task
is implemented for review, not accepted or merged. Taha remains the active
developer. Research is NOT_RUN and release remains NOT_READY.

## 2026-11-24 — F08-UI accepted and F02-STATE assigned to Burkay

Project owner Burkay Çakar (`@cakarburkayy`) explicitly accepted Taha's
F08-UI delivery and selected F02-STATE in the task chat.
[PR #57](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/57)
merged to `main` at [`637bf5d7a1141cfbf0097c72c9bb50907c0f8d20`](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/637bf5d7a1141cfbf0097c72c9bb50907c0f8d20)
from source head `a6fd50fdd03672573e7a9a13b22cc188926c9905`.
[Issue #21](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/21)
is closed as completed. The applicable hosted checks passed for both revisions.
The [main frontend run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/43626456517)
passed contract verification, 47 tests and the production build. The accepted
scope is the [fixture Issue Explorer and local choice preview](../frontend/README.md).
Real analysis and persisted approval remain outside that scope.

Rotation advances once from index 4 to index 0 using
`F08-UI:a6fd50fdd03672573e7a9a13b22cc188926c9905`. Burkay's active task is
[F02-STATE / #12](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/12).
Its two native prerequisites, [F01-ENV / #10](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/10)
and [F02-CONTRACT / #11](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/11),
are completed and recorded in the [acceptance registry](../.github/acceptance.json).
The [task plan](../.github/task-plan.json) records the assignment. F02-STATE
implementation has not started. Cafer is next after F02-STATE acceptance.

## 2026-11-24 — F02-STATE accepted

Project owner Burkay Çakar (`@cakarburkayy`) explicitly accepted F02-STATE
in the task chat. [PR #60](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/60)
merged to `main` at [`ae48c71fc7aaa437f2cfb919f0f8487e7e876af6`](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/ae48c71fc7aaa437f2cfb919f0f8487e7e876af6)
from source head `c79a463d1cf6d1a44577447c9cf30cd77350eb05`.
[Issue #12](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/12)
is closed as completed. Seven PR checks and six merge-revision checks passed.
The [acceptance registry](../.github/acceptance.json) records the run links.

The [implementation notes](F02-STATE.md) cover SQLite migration, persisted
workflow transitions and approval metadata, POST idempotency, and Redis/RQ
recovery with a single committed state event after worker interruption.
POST verification used an isolated FastAPI route. Live IssueSelection remains
part of F08-INTEGRATE. The current rotation index is 0. The handoff to Cafer
awaits a separate assignment decision.

## 2026-11-24 — F03-INPUT assigned to Cafer

Project owner Burkay Çakar (`@cakarburkayy`) authorized choosing and recording
Cafer's next task. [F03-INPUT / #13](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/13)
is the earliest implementation phase with accepted prerequisites. It covers safe intake of ZIP,
folder and snippet sources, immutable V0, independent consent records and owner
checks. The Java adapter and sandbox tasks depend on this foundation.

The sole native prerequisite, F02-STATE / #12, is closed as completed and
accepted in `main` through [PR #61](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/61).
The [native graph audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/45279992224)
verified the prerequisite graph on that merge revision. Rotation advances once
from index 0 to index 1 under
`F02-STATE:c79a463d1cf6d1a44577447c9cf30cd77350eb05`. Cafer (`@caferkilinc`)
owns F03-INPUT. Alperen Enes Yaman is next after its acceptance. F03-INPUT is
assigned, with implementation pending.

## 2026-11-26 — F03-INPUT acceptance and F04-JAVA assignment

[PR #63](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/63) merged to main at `dcef98f14655fe8520da640d2282d9acd0f9cce2` from head `82bb4dbcc5f8a435b849d01ab18a3810c5e2534f`. [Independent review](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/63#pullrequestreview-6064343265) approved that exact head. Seven distinct [PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/82bb4dbcc5f8a435b849d01ab18a3810c5e2534f/checks) and six [merge checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/dcef98f14655fe8520da640d2282d9acd0f9cce2/checks) passed. The [technical report](F03-INPUT.md) describes safe intake, immutable V0, separate consents and owner-scoped retrieval. Local test counts and loopback exercise are developer-reported; hosted checks were independently verified. Local Docker was unavailable; hosted application-stack checks passed. Actual sandbox execution remains separate.

The [acceptance registry](../.github/acceptance.json) records #13. This governance PR records the acceptance and one rotation advance from index 1 to 2 under `F03-INPUT:82bb4dbcc5f8a435b849d01ab18a3810c5e2534f`. The [task plan](../.github/task-plan.json) assigns [F04-JAVA / #14](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/14) to Alperen Enes Yaman (@Yaman-A-E), with #11 and #13 as prerequisites. Issue closure and assignment synchronization must be verified after integration before implementation. Next conditional owner: İsmail (@ismail-cevik). Research and release readiness are not established by this handoff.

## 2026-11-27 — F04-JAVA acceptance and F05-QUALITY assignment

[PR #67](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/67) merged to main at `2c3d35a70b2c94e12fe172392a6098dc0ab520d5` from head `96009c01f9882b4a554ea44d1837c3e3f05179ac`. Its implementation commit is `cf34d198a1753e84629df34cf5711b5989178c89`; the head only adds a merge of main. Seven [PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/96009c01f9882b4a554ea44d1837c3e3f05179ac/checks) and six [merge checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/2c3d35a70b2c94e12fe172392a6098dc0ab520d5/checks) passed. Governance [PR #66](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/66) first connected `tests/language_adapters` to backend-checks with JDK 21, pinned Maven and Node. Hosted backend-checks then ran the 27 adapter tests on both revisions with 27 passed and 0 skipped. The [technical report](F04-JAVA.md) describes the language router, the JavaParser Symbol Solver adapter, coordinate conversion and the capability manifest. Local Windows results are developer-reported. Two governance symlink tests and one backslash-path intake test fail on unmodified main on Windows only; hosted Linux checks passed.

**Review deviation.** No independent GitHub review was recorded on PR #67 before merge. The task named İsmail (@ismail-cevik) as reviewer, and the active developer explicitly instructed acceptance without it. A post-merge review of `96009c0` remains recommended. This record does not claim an independent review.

The [acceptance registry](../.github/acceptance.json) records #14. This governance PR records the acceptance and one rotation advance from index 2 to 3 under `F04-JAVA:96009c01f9882b4a554ea44d1837c3e3f05179ac`. The [task plan](../.github/task-plan.json) assigns [F05-QUALITY / #15](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/15) to İsmail (@ismail-cevik). It is the next ready task in plan order and its only prerequisite is #14. Its scope, acceptance criteria and allowed paths are unchanged. Issue closure and assignment synchronization must be verified after integration before implementation. Next conditional owner: Taha Uğur Toyran (@tahaugurtoyran). Quality analysis, sandbox execution and release readiness are not established by this handoff.

## 2026-11-27 — documentation maintenance after F04-JAVA acceptance

This governance maintenance (F01-GOV / #1) brings stale documentation in line with
the accepted state. It changes no product code, task assignment, acceptance record,
frozen pilot input or rotation. The active task remains F05-QUALITY / #15 for İsmail
Çevik; Taha Uğur Toyran is next after its acceptance.

- README, this status note and the roadmap now show 9 of 34 accepted tasks and the
  F05-QUALITY assignment. The F04-JAVA report no longer describes the CI gap closed
  by PR #66.
- Architecture: the local Qwen3-Coder review is shown as mandatory, and an incorrect
  model reference is removed.
- SRS TR/EN v0.4.1: the parallel refactoring limit is six everywhere (ADR 0007);
  outdated draft, pending sign-off and open PR #38 wording is corrected. FR/NFR
  identifiers, priorities and requirements are unchanged.
- PR #38 (merge `5754ed6`, 2026-10-27) and PR #45 (merge `fdd5732`, 2026-11-04) are
  recorded as merged in the SRS, experiment READMEs and related notes.
- Contract README/consumer notes reflect F02 acceptance and the Java runtime adapter.
  ADR 0003 and ADR 0005 carry amendment notes; their decision text is unchanged.
- The UML studio uses `maxParallel: 6`. The infrastructure README reflects the
  published application-stack CI.
- Governance CI and issue graph sync no longer trigger on retired bootstrap
  branches. The verification skill records that PR #48 resolved the former pilot
  manifest mismatch.

## 2026-11-28 — F05-QUALITY implementation

F05-QUALITY / #15 adds pinned PMD and CPD scans of verified Java V0 copies,
source-linked findings, XML evidence and comparable quality metrics. See the
[technical guide](F05-QUALITY.md) and [task report](../report.md) for scope and
verification. The accepted task count remains nine until the separate
acceptance record is integrated. İsmail Çevik retains active ownership.

## 2026-11-28 — F06-SANDBOX acceptance and F06-TESTS assignment

[PR #74](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/74)
merged at `a45e63824a94e0e6080fde2dd6df1b885d9a1810` from
`8a2563ac0309f71716e0c8c8e908d90bcb4a6b0f`. It delivered the isolated worker
described in the [technical report](F06-SANDBOX.md) and [handoff report](../report.md).
All seven implementation PR checks and six main checks passed. Real sandbox
acceptance workloads were NOT_RUN. No independent review was recorded.

The developer explicitly accepted the merged delivery and authorized rotation.
The [acceptance registry](../.github/acceptance.json) records #16. The
[task plan](../.github/task-plan.json) advances the rotation once from index 4
to 0 under `F06-SANDBOX:8a2563ac0309f71716e0c8c8e908d90bcb4a6b0f`. Burkay Çakar
(@cakarburkayy) is the new active owner for [F06-TESTS #17](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/17).
Its accepted prerequisites are #9, #14 and #16. Release remains NOT_READY.

## 2026-11-30 — F06-TESTS acceptance

F06-TESTS #17 delivers Java build, Surefire test and JaCoCo LINE evidence from the Linux sandbox. The expanded V0 suite passed all 11 cases before the new test manifest was sealed. It measured 27 of 27 executable lines in Inventory.java. The [technical report](F06-TESTS.md) links the inputs, commands and fingerprints. The [merged implementation](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/77) passed eight PR checks and seven main checks. The separate acceptance record advances rotation once to Cafer Kılınç. The independent review requests had no submitted review at merge.


## 2026-12-01 — F07A-SCAN acceptance and F08-INTEGRATE handoff

F07A adds local deterministic scanners, CIR-backed security observations and
masked UI, prompt, log and PDF output. [PR #84](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/84)
merged at `eab4867ddb4392b1609aa4892120f066fb9bcd6b` from head
`72aa62fb7c0a86985fa01f765511ed67ed23d0b2`. Eight applicable PR checks passed.
The `pull_request` jobs used checkout `52a070ad33191e6d73bc3e3ad5872bd8a8dc1ab7`
and the dependency audit ran on the trusted base. Seven applicable `main` checks
passed on the merge SHA. Gitleaks, Semgrep and OSV-Scanner each ran in hosted CI
with zero skips in the scanner tests. Independent review was requested. No review
was submitted by merge. See the [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/eab4867ddb4392b1609aa4892120f066fb9bcd6b/docs/F07A-SCAN.md),
[task report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/eab4867ddb4392b1609aa4892120f066fb9bcd6b/report.md) and
[main scanner results](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/46600652176/job/142480738124).

The [acceptance registry](../.github/acceptance.json) records #18 and the
[task plan](../.github/task-plan.json) advances the rotation once from index 1
to 2 under `F07A-SCAN:72aa62fb7c0a86985fa01f765511ed67ed23d0b2`. The task registry
assigns [F08-INTEGRATE #22](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/22) to Alperen Enes Yaman
(@Yaman-A-E) after verification of the four native prerequisites (#21, #15,
#17 and #18). The GitHub issue still listed @tahaugurtoyran when verified.

[Issue #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/19) was closed on GitHub. Its F07B-PILOT task remains
BLOCKED in the registry pending [GPU access](DECISIONS/0007-local-llm-and-approval-authority.md)
and verified acceptance evidence. Release remains NOT_READY.

## 2026-12-02 — F08-INTEGRATE task delivery

[F08-INTEGRATE #22](F08-INTEGRATE.md) connects the authenticated Issue Explorer
to PMD/CPD findings and an observed frozen sandbox baseline. The approval
commits an immutable source-bound selection and an audit record. The real
upload integration checks repeated requests, missing consent and a broken
baseline without writing a refactoring job. The [task report](../report.md)
records the local and published evidence. The task remains assigned to
@Yaman-A-E pending a separate acceptance record. Release remains NOT_READY.

## 2026-12-02 — F08-INTEGRATE acceptance and F09-CONTEXT assignment

[F08-INTEGRATE #22](F08-INTEGRATE.md) was delivered in [PR #88](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/88)
and merged at 9f0048034103061ea24b6d731d432b1c436eb291. Nine PR checks and eight main checks passed.
The real upload and selection scenario and the baseline refusal cases passed
on both revisions with zero skips. The first PR backend attempt received
HTTP 429 from Maven Central. Its single rerun passed. Independent review was
requested, with no submission by the task merge. See the
[pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/9f0048034103061ea24b6d731d432b1c436eb291/report.md) and
[main sandbox results](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/46794810905/job/143166161908).

The [acceptance registry](../.github/acceptance.json) records #22. Rotation
advances once from index 2 to 3. The registry assigns
[F09-CONTEXT #23](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/23) to İsmail Çevik (@ismail-cevik)
after verification of native prerequisites #11 and #14. Fourteen of the
34 tasks are accepted. Release remains NOT_READY.

## 2026-12-02 — Resource readiness and local context packaging

The developer's reviewed measurement archive and Groq model-discovery output are recorded in [resource readiness](DECISIONS/LOCAL_AI_RESOURCE_READINESS_2026-12-02.md). #19 and #25 are returned to NOT STARTED; the earlier BLOCKED notes above are historical. Neither task is accepted. #23 remains assigned to İsmail Çevik. The [local review context contract](LOCAL_AI_CONTEXT_PACKAGING.md) defines token-aware, dependency-aware unit construction and one-slot inference for #20; implementation and representative local review tests remain pending. No product code, acceptance, rotation or graph changes.

## 2026-12-03 — F09-CONTEXT implementation

[F09-CONTEXT #23](F09-CONTEXT.md) connects the persisted Gate 1 approval,
immutable V0 and F04 symbol evidence to a masked and token-bounded CIR package.
Missing symbol links, external calls and unreviewed effects remain visible in
incomplete context. The [delivery report](../report.md) records local results.
See [PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91) for independent review and hosted checks. Separate acceptance is pending.

## 2026-12-03 — F09-CONTEXT acceptance and F07B-PILOT assignment

[PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91) delivered F09-CONTEXT at head
`a866c28787b859507dc6a52e9c06acc75755d884` and merged to main at
`12c892c868344cf48f8d65be1c95f561ca457d46`. Six PR checks and six main checks passed,
including 17 F09 context and Gate 1 tests on each revision. The full Windows
adapter run had eight matching baseline failures. The required hosted Linux
adapter suite passed. Review was requested, with no submission before task
merge. See the [pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/12c892c868344cf48f8d65be1c95f561ca457d46/report.md)
and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/12c892c868344cf48f8d65be1c95f561ca457d46/docs/F09-CONTEXT.md).

The [original dependency audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47148078886)
failed at startup. The [GitHub recovery audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47164985674/job/144462507599) confirmed the
exact PR, base, final head and merge on trusted main, and both accepted
native prerequisites, #11 and #14.

The [acceptance registry](../.github/acceptance.json) records #23. Rotation
advances once from index 3 to 4. The [task plan](../.github/task-plan.json)
assigns [F07B-PILOT #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/19) to Taha Uğur Toyran
(@tahaugurtoyran) after verification of its accepted native prerequisite #8.
Fifteen of the 34 tasks are accepted. Release remains NOT_READY.

## 2026-12-03 — F07B-PILOT archived evidence review

The [F07B-PILOT technical report](F07B-PILOT.md) records the Qwen3-Coder source,
GGUF and llama.cpp identities and links the
[compatibility record](DECISIONS/LOCAL_MODEL_PILOT_2026-12-03.md) with archived
8K and 16K loading, memory and latency evidence. The task owner requested use of
existing evidence only. Live target verification and pilot acceptance remain
pending. F07B-PILOT remains the active assigned task.

## 2026-12-03 — F07B-PILOT acceptance and F07B-LOCAL assignment

[Task PR #94](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/94) merged at `0db12f6081c0e7ec007edd324290608038ea118b` from head `bf61997924c0033c5467ab67e2fdc59740f95db4`. The
[PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/bf61997924c0033c5467ab67e2fdc59740f95db4/checks) and [main CI](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/0db12f6081c0e7ec007edd324290608038ea118b/checks)
passed, including the original task dependency audit on the PR head. Review was
requested and no review was submitted before merge.

The [acceptance registry](../.github/acceptance.json) records the developer-approved
exception for [#19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/19). Taha Uğur Toyran approved the existing
2026-12-02 Windows/Vulkan RX 9070 XT loading, 8K and 16K memory and latency
evidence for this pilot. Live measurement remains NOT_RUN. Current device access,
local binaries, exact timeout thresholds and peak process RAM were not established
by this review. The exception is limited to #19.

After [native prerequisites #18 and #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/20) were verified, rotation
advanced once from index 4 to 0. The registry assigns F07B-LOCAL #20 to Burkay
Çakar (@cakarburkayy). Sixteen of 34 tasks are accepted. Release remains NOT_READY.

## 2026-12-05 — F07B-LOCAL implementation and evaluation

The [F07B-LOCAL report](F07B-LOCAL.md) describes the optional review worker,
source-bound unconfirmed evidence, loopback transport and deterministic fallback.
The [delivery report](../report.md) tracks the real model and independent-label
results required for acceptance. Burkay Çakar (@cakarburkayy) remains the
assigned developer for #20. Release remains NOT_READY.

## 2026-12-05 — F07B-LOCAL acceptance and F09-SCHED assignment

[Task PR #96](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/96) merged at
`1e68fd85cb75af5ec8ee490a882b03623e4071e1` from head `5447011f1bfe75116f2cbac29ec3858619146367`.
[PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/5447011f1bfe75116f2cbac29ec3858619146367/checks) and
[main CI](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/1e68fd85cb75af5ec8ee490a882b03623e4071e1/checks) passed. Independent GitHub review
was requested and no GitHub review was submitted before merge.

The [technical report](F07B-LOCAL.md) records the live 10,700-token RTX 4070 run
and the 30-case evaluation. The two label lists agree on all cases. The shipped
review remains unconfirmed and the reported precision is 13/22.

The registry advances once from Burkay Çakar (index 0) to Cafer Tayyar Kılınç
(index 1) for [F09-SCHED #24](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/24), whose verified native prerequisite
is [F09-CONTEXT #23](F09-CONTEXT.md). Seventeen of 34 tasks are accepted.
Release remains NOT_READY.

## 2026-12-05 — F09-SCHED implementation

The [technical report](F09-SCHED.md) describes the approved task DAG, conflict
ordering and six-job scheduler. Real concurrent tests exercise isolated V0
copies, shared-contract serialization, cancellation and late results. The
[delivery report](../report.md) records the check outcomes. Separate acceptance
is pending and the active task remains F09-SCHED #24.

## 2026-12-05 — F09-SCHED acceptance and F10-PATCH assignment

[Task PR #98](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/98) merged at
`dc474b5664897d048daea38a0dd10208926e14a8` from head `fc819b865425fd59f2196827c612666e3103aaa6`.
The [PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/fc819b865425fd59f2196827c612666e3103aaa6/checks) and [main checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/dc474b5664897d048daea38a0dd10208926e14a8/checks) passed, including the
backend suite and the Java pilot. The first main pilot attempt received HTTP 429
from Maven Central. The one infrastructure retry passed. Independent review was requested from İsmail Çevik and no review was submitted before merge.

The [pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dc474b5664897d048daea38a0dd10208926e14a8/report.md) and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dc474b5664897d048daea38a0dd10208926e14a8/docs/F09-SCHED.md) record
six concurrent jobs, serialization, cancelled-work handling and immutable V0
copies. The [acceptance registry](../.github/acceptance.json) preserves evidence
for the actual product merge.

Rotation advances from Cafer Tayyar Kılınç (index 1) to Alperen Enes Yaman
(index 2). The registry assigns [F10-PATCH #25](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/25), whose native
prerequisites #13, #22 and #24 are verified. Eighteen of 34 tasks are accepted.
Release remains NOT_READY.


## 2026-12-05 — F10-PATCH implementation draft

F10-PATCH #25 remains assigned to Alperen Enes Yaman. The [provider worker](F10-PATCH.md) binds Groq requests to the approved V0, file scope, masked input and owner cloud consent. The local F10 cases passed. The final real response had one file header and no unified-diff hunk. The gate rejected it, and the real provider criterion is blocked. [Delivery report](../report.md)


## 2026-12-05 — F10-PATCH structured Groq response verified

The task adapter now requires a structured first edit and derives the unified hunk header locally. Thirty focused tests passed. A single Free-plan Groq GPT OSS 20B request produced an admitted one-file diff against masked synthetic input. The artifact passed Git apply check and V0 remained unchanged. [Technical report](F10-PATCH.md) · [Task PR #100](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100)

## 2026-12-05 — F10-PATCH acceptance and F11-VALIDATE assignment

[Task PR #100](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100) merged at 78c23df42d6f85d91cf871f5eb0081b2005fefcd from ab876b9547908fbfbb119b5bc4a06e59852f7d43. [The pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/78c23df42d6f85d91cf871f5eb0081b2005fefcd/report.md) records the structured Groq response, V0 integrity and Git apply evidence. The final PR and main backend jobs each passed 41 backend tests, 134 language-adapter cases including 30 F10 cases, and four real scanner smoke tests. The task dependency audit, governance, Java pilot and application checks passed. Independent review was requested and no review was submitted before merge. Rotation advances from index 2 to 3 for [F11-VALIDATE #26](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/26), assigned to İsmail Çevik. Its native prerequisites are #17, #25 and #18.

## 2026-12-05 — F11-RETRY delivery

The [retry worker](F11-RETRY.md) uses the approved Gate 1 target for an initial proposal and up to two corrections. The durable SQLite history retains sanitized failure evidence and independent transport events. The active registry task remains F11-RETRY #27. Hosted verification and the separate acceptance are pending. [Delivery evidence](../report.md)

## 2026-12-05 — F11-RETRY acceptance and F12-REVIEW assignment

[Task PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104) merged at `dacdf96e49bfb77134abcec51175e7c910103259` from `0f32102076fd611aca2e87f0f523969cfb469e3b`.
The [pinned delivery](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dacdf96e49bfb77134abcec51175e7c910103259/report.md) and
[technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dacdf96e49bfb77134abcec51175e7c910103259/docs/F11-RETRY.md) record the retry worker.
The Linux Java acceptance job ran the sealed 11-case regression suite through a rejected
proposal and a passing correction. PR and actual main CI passed. Independent review was requested from @cakarburkayy. No review had been submitted at merge. Main required zero approving reviews.
The first main backend run reached 41 passing backend tests and 4 passing scanner smoke tests. Maven Central then returned HTTP 429. [Attempt 1](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47563047404/attempts/1) records the failure. [Attempt 2](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47563047404/attempts/2) passed on the same merge, with 135 adapter tests and 12 executed PMD/CPD cases.
The registry advances once from rotation index 4 to 0 for
[F12-REVIEW #28](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/28), assigned to Burkay Çakar. Its native prerequisites
are #11 and #21. Release remains NOT_READY.

## 2026-12-08 — F12-REVIEW delivery

The [patch-review workspace](F12-REVIEW.md) displays read-only Monaco hunks and independent CIR evidence. Its normal approval path checks current snapshot and candidate eligibility. Draft metadata has its own export action. Hosted verification and separate acceptance are pending. [Delivery evidence](../report.md)

## 2026-12-08 — F12-REVIEW acceptance and F12-FINAL assignment

[Task PR #106](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/106) merged from `aa648f625c090c1bb6685b93f3163a62cbe84d50` at `a496c2a2662935e938248dfdc8b2f0feff7188f8`.
The [pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/a496c2a2662935e938248dfdc8b2f0feff7188f8/report.md) and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/a496c2a2662935e938248dfdc8b2f0feff7188f8/docs/F12-REVIEW.md) record fixture review and local browser evidence. [PR CI](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/aa648f625c090c1bb6685b93f3163a62cbe84d50/checks) and [actual main CI](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/a496c2a2662935e938248dfdc8b2f0feff7188f8/checks) passed.
Independent review was requested from @caferkilinc. No review had been submitted at merge. Main required zero approving reviews.
The registry advances from rotation index 0 to 1 and assigns [F12-FINAL #29](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/29) to Cafer Tayyar Kılınç. Its native prerequisites are #26, #27 and #28. Release remains NOT_READY.

## 2026-12-08 — F12-FINAL implementation verification

The [Gate 2 server and final ZIP](F12-FINAL.md) are in verification. Java security coverage is pending under the current scanner policy. The active assignment and accepted-task count remain at #29 and 22.

## 2026-12-09 — F13-BASIC implementation verification

The [owner History view and evidence report](F13-BASIC.md) are in verification in [task PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112). The separate acceptance and registry handoff remain pending. See the [delivery report](../report.md).

## 2026-12-09 — F13-BASIC acceptance and F13-ADV assignment

[Task PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112) merged from 7547453af03e1f5e0d572cdb212b518c8f8c5746 to actual main 2ffef051d847b1bbd217ad035746dd6150e19400.
The [pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/2ffef051d847b1bbd217ad035746dd6150e19400/report.md) and
[technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/2ffef051d847b1bbd217ad035746dd6150e19400/docs/F13-BASIC.md) describe the owner
History view, comparison, HTML export and unchanged Gate 2 ZIP behavior.
[PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/7547453af03e1f5e0d572cdb212b518c8f8c5746/checks) and
[actual main checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/2ffef051d847b1bbd217ad035746dd6150e19400/checks) passed.
Independent review was requested from @cakarburkayy. No review had been submitted at merge. Main required zero approving reviews.

The rotation advances from index 2 to 3 for [F13-ADV #31](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/31)
and İsmail Çevik. The only direct native prerequisite is #30.

## 2026-12-10 — F13-ADV delivery in verification

[Task PR #114](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/114) delivers the [advanced report](F13-ADV.md) with an owner-scoped PDF, independent
downloads, source-linked History and optional model selection of verified
evidence. The [delivery report](../report.md) records local evidence and the
remaining hosted checks. The registry owner remains İsmail Çevik (rotation 3).

## 2026-12-10 — F13-ADV acceptance and F14-PY assignment

[Task PR #114](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/114) merged from 3ca6878f07db83307a6fbb32af3c6681f6fb8fc5 to main 287367e7c1ddc4f548d77e5a4c7c974725f6dd29.
[Pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/287367e7c1ddc4f548d77e5a4c7c974725f6dd29/report.md) and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/287367e7c1ddc4f548d77e5a4c7c974725f6dd29/docs/F13-ADV.md) document the delivery.
The real Java acceptance passed on the [PR](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/48411108480/job/148686828501) and [main](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/48412620507/job/148692039693).
Independent review was requested from @cakarburkayy. No review had been submitted at merge. Main required zero approving reviews.

Rotation advances once from index 3 to 4 for [F14-PY #32](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/32) and Taha Uğur Toyran.
The next native prerequisites are accepted issues #14 and #30.

## 2026-12-10 — F14-PY implementation submitted

[Task PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117)
adds CPython AST and LibCST analysis, Ruff quality evidence and a sealed
pytest/coverage.py path on the existing sandbox. The Linux PR and merge
checks govern explicit acceptance. Taha Uğur Toyran remains the active owner.

## 2026-12-10 — F14-PY acceptance and F14-JSTS assignment

[PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117) passed its final hosted checks and the checks on the actual
main merge. The Linux sandbox verified two passing frozen pytest cases,
four covered Python statements and the Java E2E suite without unexpected skips.
Independent review was requested and the observed result is recorded in the
registry. Rotation advances once from 4 to 0 for Burkay Çakar and [F14-JSTS #33](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/33).

## 2026-12-13 — F14-JSTS local implementation

The [JavaScript and TypeScript adapters](F14-JSTS.md) and real guest fixture evidence are ready in the task checkout. The scope amendment has merged. Hosted verification and separate acceptance are pending. See the [delivery report](../report.md).

## 2026-12-13 — F14-JSTS acceptance and F14-CS assignment

[Task PR #120](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120) merged from e12973ce7e5237befbc84940e7dc3273adafbba4 to main a312507e59f0c6e76eb148231a3613c447fe68a1.
The [pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/a312507e59f0c6e76eb148231a3613c447fe68a1/report.md) and
[pinned technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/a312507e59f0c6e76eb148231a3613c447fe68a1/docs/F14-JSTS.md) cover the two
language adapters and the sealed component test evidence.
[PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/e12973ce7e5237befbc84940e7dc3273adafbba4/checks) and
[actual main checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/a312507e59f0c6e76eb148231a3613c447fe68a1/checks) passed. Both F06 runs
passed 64 tests, including eight Java sandbox tests and four JS/TS scenarios,
with zero skips. The initial PR backend run hit a Maven artifact resolution
failure and one retry passed. Independent review was requested from
@tahaugurtoyran. No review was submitted at merge and main required zero.

The registry advances once from rotation index 0 to 1 for [F14-CS #40](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/40)
and Cafer Tayyar Kılınç. Its native prerequisites are #11, #16 and #26.

## 2026-12-13 — F14-CS task delivery

The [C# adapter](F14-CS.md) adds source-bound Roslyn analysis, an offline .NET execution profile and isolated candidate validation. The [delivery report](../report.md) records local evidence. Hosted verification and separate acceptance are pending for active owner Cafer Tayyar Kılınç.

## 2026-12-14 — F14-CS acceptance and F14-GO assignment

[Task PR #123](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/123) merged at 6a902d51e70fad8b32875edba78c25e495262832. The [pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/6a902d51e70fad8b32875edba78c25e495262832/report.md), [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/6a902d51e70fad8b32875edba78c25e495262832/docs/F14-CS.md), [PR Linux acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49157530243/job/151218440730) and [main Linux acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49158763437/job/151222435020) record the verified evidence. Both Linux runs passed 71 tests with zero skips. The registry advances from rotation 1 to 2 for Alperen Enes Yaman (@Yaman-A-E) and [F14-GO #41](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/41).

## 2026-12-15 — F14-GO task delivery

The [Go adapter](F14-GO.md) adds module-scoped parser and type evidence, an offline
Go sandbox profile and separate passing and regression candidate scenarios.
The [delivery report](../report.md) records the baseline and evidence.
Hosted verification and separate acceptance are pending for Alperen Enes Yaman.

## 2026-12-15 — F14-GO acceptance and F14-CPP assignment

[Task PR #129](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/129) merged at 8a363660bee61ae44d067013649fc71c36839f83. The
[pinned delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/8a363660bee61ae44d067013649fc71c36839f83/report.md), [technical report](F14-GO.md),
[PR Linux acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49619511152/job/152810634320) and [main Linux acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49622659907/job/152821900073)
record 78 tests per run with zero skips and verify both Go candidate decisions.
The registry advances once from rotation 2 to 3 for İsmail Çevik (@ismail-cevik) and
[F14-CPP #42](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/42).

## 2026-12-16 — F14-CPP task delivery

The [Clang adapter](F14-CPP.md) adds verified-source compilation context, symbol and include analysis, and a sealed Linux CMake/CTest and LLVM coverage profile. Hosted verification and a separate acceptance PR are pending.

## 2026-12-16 — F14-CPP acceptance and F14-MIX assignment

[Task PR #132](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/132) merged at `23079e448bebfc9afa2935a7b84053b0b374d36f`. The pinned [delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/23079e448bebfc9afa2935a7b84053b0b374d36f/report.md) and [technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/23079e448bebfc9afa2935a7b84053b0b374d36f/docs/F14-CPP.md) accompany [PR Linux acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49659808159/job/152955011849) and [main Linux acceptance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/49662618129/job/152965051810). Those runs passed 87 and 87 tests respectively with zero skips. GitHub recorded zero submitted reviews at the task merge. The registry advances once from 3 to 4 for Taha Uğur Toyran and [F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/34).

## 2026-12-20 — F14-MIX task delivery

[F14-MIX](F14-MIX.md) connects validated component capabilities to the Issue Explorer and adds the mixed-snapshot F06 matrix. Hosted verification and separate acceptance apply.

## 2026-12-20 — F14-MIX acceptance and F15-P0 assignment

[task PR #137](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137) merged at d4b1f3ae6d6390599843e7a40d89a135c5850427. PR and main F06 each passed 97 tests with zero skips, including all seven real mixed component profiles. Main backend passed 163 adapter tests after one retry for Maven Central HTTP 429. Independent review was requested from @ismail-cevik. GitHub recorded zero submitted reviews at task merge. Burkay Çakar (@cakarburkayy) owns [F15-P0 #35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35) at rotation index 0.
