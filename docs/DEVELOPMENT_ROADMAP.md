# Genesis v2.0 transition and mandatory release scope

**Current state (F15-HANDIN #37)** — [Paired study](F15-EXPERIMENT.md) completed 108/108 local executions across 18 Python functions. Median speedup was 1.245× with two workers. Most findings concerned missing docstrings. [Cloud validation](CLOUD-155.md) is separate. 33 of 34 tasks are accepted. [#36](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/162) is verified. The final task [#37](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/37) is assigned to İsmail Çevik (ismail-cevik) for reproducibility, demo and academic delivery. Release approval remains pending. Earlier entries are historical.

> **F15-P0 update (#156)** — [Local and mixed verification](DECISIONS/0011-local-mixed-delivery.md) requires a single eight-root ZIP and both approvals. [Cloud matrix #155](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/155) remains required before release. Earlier progress entries describe prior runs.

**F15-P0 checkpoint.** #148 merged. Before #36, verify live generation per
language and persist the two mixed approvals, dependency receipts and
combined artifact under [ADR 0010](DECISIONS/0010-mixed-snapshot-verification.md).
#147 belongs to the same #35 acceptance.

> [F15-P0 #35](F15-P0.md) remains blocked after the [121-case local run](../tests/e2e/f15-p0/linux-121.json). Verify the real multi-job flow after the [offline approval checks](F15-P0.md#two-job-approval-checks). Resolve permitted live generation and the mixed validation contract before acceptance or #36 handoff.

> **Live-state precedence:** This roadmap preserves dated historical planning snapshots. As of F14-MIX acceptance (2026-12-20), the native graph is 34 tasks / 69 edges. Thirty-one tasks are accepted (F00-PLAN, F00-V0, F01-GOV, F01-ENV, F02-CONTRACT, F02-STATE, F03-INPUT, F08-UI, F04-JAVA, F05-QUALITY, F06-SANDBOX, F06-TESTS, F07A-SCAN, F08-INTEGRATE, F09-CONTEXT, F07B-PILOT, F07B-LOCAL, F09-SCHED, F10-PATCH, F11-VALIDATE, F11-RETRY, F12-REVIEW, F12-FINAL, F13-BASIC, F13-ADV, F14-PY, F14-JSTS, F14-CS, F14-GO, F14-CPP, F14-MIX). Burkay Çakar owns [F15-P0 #35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35). Always re-fetch current `main`, registry, acceptance and the active issue before a new task. Approved SRS is v0.4.1 ([ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md)). Follow the [Codex-native protocol and activation conditions](governance/PROJECT_GENESIS_CODEX_NATIVE_PROTOCOL_V3.md) for execution governance. Dated approval and assignment statements below record their historical policy and state.

Owner decision (2026-10-27): 31 existing technical issues and 54 original dependencies are retained, with three new unassigned P0 issues (#40–#42) and a staged 34-task / 69-edge dependency graph, but fixed implementation assignments are removed. Java, Python, JavaScript, TypeScript, Qwen3-Coder 30B-A3B, mixed projects and evidence-linked HTML/PDF are all first-delivery **P0**. Historical estimates below are not current staffing commitments; the single active developer follows Burkay → Cafer → Alperen Enes Yaman → İsmail → Taha Uğur Toyran. PR #38 is pre-Genesis bootstrap and was merged to `main` on Burkay Çakar's explicit approval (`5754ed6eeaeef0cce9bc46264c8baeddfb62f88c`). The former sole-approver rule was retired by [ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md) on 2026-11-25; pull requests follow the GitHub development workflow. See [TR SRS](SRS.md) and [EN SRS](SRS_EN.md).

# Development Roadmap — PROJECT GENESIS v2.0

**Status:** Owner-approved implementation roadmap. Sequential execution IN_PROGRESS, native 34-task/69-edge graph VERIFIED and 31 of 34 tasks accepted. F09-CONTEXT #23 is accepted after [PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91) merged. [F07B-PILOT #19](F07B-PILOT.md) was accepted with archived evidence under a developer-approved exception. Live pilot measurement remains NOT_RUN. [F07B-LOCAL #20](F07B-LOCAL.md) is accepted after [PR #96](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/96). [F09-SCHED #24](F09-SCHED.md) is accepted after [PR #98](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/98). [F10-PATCH #25](F10-PATCH.md) is accepted after [PR #100](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100). [F11-VALIDATE #26](F11-VALIDATE.md) is accepted after [PR #102](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102). [F11-RETRY #27](F11-RETRY.md) is accepted after [PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104). [F12-REVIEW #28](F12-REVIEW.md) is accepted after [PR #106](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/106). [F12-FINAL #29](F12-FINAL.md) is accepted after [PR #108](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/108) verified combined validation and owner-only ZIP download on a real quality target. [F13-BASIC #30](F13-BASIC.md) is accepted after [PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112). [F13-ADV #31](F13-ADV.md) is accepted after [PR #114](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/114). [F14-PY #32](F14-PY.md) is accepted after [PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117). [F14-JSTS #33](F14-JSTS.md) is accepted after [PR #120](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120). [F14-CS #40](F14-CS.md) is accepted after [PR #123](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/123). [F14-GO #41](F14-GO.md) is accepted after [PR #129](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/129). [F14-CPP #42](F14-CPP.md) is accepted after [PR #132](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/132). [F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/34) is accepted via [task PR #137](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137). [F15-P0 #35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35) is assigned to Burkay Çakar. **Original planning date:** 2026-10-27. **Delivery target:** 2027-01-01, exact time UNKNOWN.

**2026-12-02 resource update:** #19 and #25 resource-only blockers have been resolved ([evidence](DECISIONS/LOCAL_AI_RESOURCE_READINESS_2026-12-02.md)); formal task acceptance and all prerequisite checks remain mandatory. [Local context packaging](LOCAL_AI_CONTEXT_PACKAGING.md) specifies implementation for #20. No change to the current #23 assignment or task graph.

**2026-12-20 decision update:** [ADR 0008](DECISIONS/0008-method-scoped-patch-generation.md) makes patch generation method-scoped. It also widens the not-started F15-P0 #35 to implement this rule and connect the existing Gate 1 → patch → validation → Gate 2 stages in the product runtime, because only tests call the patch path today. F15-EXPERIMENT #36 reports per-unit outcomes. The rotation, F14-MIX #34 and the 34-task / 69-edge graph are unchanged.

## Authority and ordering

Technical source: owner-supplied Master Architecture v2.0 and Step-by-Step Development Guide v2.0, [Turkish SRS](SRS.md), [English SRS](SRS_EN.md). Execution source: the [GitHub development workflow (protocol v3)](governance/PROJECT_GENESIS_CODEX_NATIVE_PROTOCOL_V3.md); the earlier Genesis v2.0/v2.1 protocols are historical. The 31 original tasks/54 native edges remain intact; the 34-task/69-edge live graph was independently verified. Historical date windows are nonbinding estimates, not proof of future feasibility.

Only ONE active implementation developer at a time: Burkay → Cafer → Alperen Enes Yaman → İsmail → Taha Uğur Toyran → repeat. Use the currently effective policy to authorize the registered task and verify its hard prerequisites. Current execution state is in `.github/task-plan.json#sequential_execution` and [project status](PROJECT_STATUS.md). The task registry and GitHub native issue edges govern dependencies.

**Scope elevation approved 2026-10-26:** the local security model (#19–#20; now Qwen3-Coder 30B-A3B, originally Falcon-Mamba 7B), full PDF reports (#31), Python (#32), JavaScript/TypeScript (#33) and mixed language (#34) are first-delivery **P0** obligations. P1-only historical scheduling cannot defer them. C#, Go and C++ are mandatory first-delivery P0 under the 2026-10-27 owner decision. Each requires real adapter/source symbols, tests, coverage, safely validated patch E2E and release evidence. P0 may be implemented in dependency order, not concurrently. No unapproved scope change. *(2026-11-25: local security model changed to Qwen3-Coder 30B-A3B by ADR 0007.)*

## Six research work packages (not developer assignments)

| Package | Focus | GitHub issue |
|---|---|---|
| İP1 | Experiment baseline and platform contracts | #2 |
| İP2 | Language adapters, initial quality and behavior measurement | #3 |
| İP3 | Deterministic security and mandatory Qwen3-Coder | #4 |
| İP4 | Approval 1, dependency-aware context and controlled patching | #5 |
| İP5 | Evidence-based validation, final version and reporting | #6 |
| İP6 | Mandatory multilingual expansion and empirical evaluation | #7 |

## Technical task registry and mandatory dependencies — revised 2026-10-27

**34 P0 tasks = 31 original + 3 additional (#40–#42).** The original 54 native dependency edges remain, with 15 added and the complete 69-edge native graph verified. Prerequisite acceptance is still checked separately for each next task; a dependency edge is not completion evidence.

| Plan ID | Issue | P | Scope | Prerequisite Plan IDs | Registry status |
|---|---:|---|---|---|---|
| F00-PLAN | #8 | P0 | Freeze scope, evidence protocol and resource decisions | — | VERIFIED_COMPLETE (PR #44 merged; #8 closed) |
| F00-V0 | #9 | P0 | Prepare working Java pilot and immutable experiment baseline | F00-PLAN | VERIFIED_COMPLETE — PR #45 merged; accepted Cafer handoff |
| F01-GOV | #1 | P0 | Establish team workflow, dependency gate and project controls | — | VERIFIED_COMPLETE (PR #38) |
| F01-ENV | #10 | P0 | Create reproducible development services and real application checks | F01-GOV | VERIFIED_COMPLETE (PR #55) |
| F02-CONTRACT | #11 | P0 | Approve CIR, LanguageAdapter and API contracts for parallel development | F00-PLAN | VERIFIED_COMPLETE (PR #52) |
| F02-STATE | #12 | P0 | Implement metadata, state machine, queue and idempotency | F02-CONTRACT, F01-ENV | VERIFIED_COMPLETE (PR #60) |
| F03-INPUT | #13 | P0 | Implement safe upload, consent and immutable artefacts | F02-STATE | VERIFIED_COMPLETE (PR #63) |
| F04-JAVA | #14 | P0 | Implement Language Router and Java symbol adapter | F02-CONTRACT, F03-INPUT | VERIFIED_COMPLETE (PR #67) |
| F05-QUALITY | #15 | P0 | Normalize real quality findings and comparable metrics | F04-JAVA | VERIFIED_COMPLETE — accepted |
| F06-SANDBOX | #16 | P0 | Build isolated worker execution with resource limits | F01-ENV, F03-INPUT | VERIFIED_COMPLETE under recorded acceptance (PR #74); runtime tests NOT_RUN |
| F06-TESTS | #17 | P0 | Freeze baseline tests and parse build/test/coverage evidence | F00-V0, F04-JAVA, F06-SANDBOX | VERIFIED_COMPLETE (PR #77) |
| F07A-SCAN | #18 | P0 | Integrate deterministic security scans and redaction | F05-QUALITY, F03-INPUT | VERIFIED_COMPLETE |
| F07B-PILOT | #19 | P0 | Verify GPU access, model variant and runtime compatibility | F00-PLAN | VERIFIED_COMPLETE ([archived evidence](F07B-PILOT.md), developer-approved exception, live pilot NOT_RUN) |
| F07B-LOCAL | #20 | P0 | Serve Local AI review and evaluate labelled security examples | F07B-PILOT, F07A-SCAN | VERIFIED_COMPLETE ([live benchmark and evaluation](F07B-LOCAL.md)) |
| F08-UI | #21 | P0 | Build first approval UI against approved API fixtures | F02-CONTRACT, F01-ENV | VERIFIED_COMPLETE (PR #57) |
| F08-INTEGRATE | #22 | P0 | Integrate real issue selection and approval snapshot | F08-UI, F05-QUALITY, F06-TESTS, F07A-SCAN | VERIFIED_COMPLETE |
| F09-CONTEXT | #23 | P0 | Build dependency-aware context and symbol/test references | F02-CONTRACT, F04-JAVA | VERIFIED_COMPLETE |
| F09-SCHED | #24 | P0 | Implement conflict DAG and bounded parallel scheduling | F09-CONTEXT | VERIFIED_COMPLETE ([scheduler](F09-SCHED.md)) |
| F10-PATCH | #25 | P0 | Implement real provider patch generation and scope guard | F03-INPUT, F08-INTEGRATE, F09-SCHED | VERIFIED_COMPLETE |
| F11-VALIDATE | #26 | P0 | Implement candidate validation and dual result states | F06-TESTS, F10-PATCH, F07A-SCAN | VERIFIED_COMPLETE ([validation evidence](F11-VALIDATE.md)) |
| F11-RETRY | #27 | P0 | Implement bounded retry with recorded feedback | F11-VALIDATE | VERIFIED_COMPLETE ([retry evidence](F11-RETRY.md)) |
| F12-REVIEW | #28 | P0 | Implement diff review and second approval UI | F08-UI, F02-CONTRACT | VERIFIED_COMPLETE ([fixture delivery](F12-REVIEW.md)) |
| F12-FINAL | #29 | P0 | Combine approved patches, revalidate and export final ZIP | F11-VALIDATE, F11-RETRY, F12-REVIEW | VERIFIED_COMPLETE ([combined validation and ZIP](F12-FINAL.md)) |
| F13-BASIC | #30 | P0 | [Report real before/after values and basic history](F13-BASIC.md) | F12-FINAL, F05-QUALITY | VERIFIED_COMPLETE via [PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112) |
| F13-ADV | #31 | P0 | [Add PDF and extended report/history presentation](F13-ADV.md) | F13-BASIC | VERIFIED_COMPLETE via [PR #114](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/114) |
| F14-PY | #32 | P0 | [Python AST, quality and isolated tests](F14-PY.md) | F13-BASIC, F04-JAVA | VERIFIED_COMPLETE via [PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117) |
| F14-JSTS | #33 | P0 | [JavaScript and TypeScript analysis and isolated tests](F14-JSTS.md) | F13-BASIC, F04-JAVA | VERIFIED_COMPLETE via [PR #120](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120) |
| F14-MIX | #34 | P0 | Validate mixed-language capability integration | F14-PY, F14-JSTS, F14-CS, F14-GO, F14-CPP | VERIFIED_COMPLETE via [task PR #137](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137) |
| F15-P0 | #35 | P0 | Run P0 acceptance and regression checks under [ADR 0008](DECISIONS/0008-method-scoped-patch-generation.md) and [ADR 0009](DECISIONS/0009-patch-job-provenance.md) | F13-BASIC, F13-ADV, F07B-LOCAL, F14-MIX | ASSIGNED (Burkay Çakar), #147 technical work by Cafer Tayyar Kılınç, [Linux test evidence](F15-P0.md) recorded, live model and combined ZIP evidence pending |
| F15-EXPERIMENT | #36 | P0 | Evaluate refactoring tasks and sequential versus parallel execution | F15-P0, F00-PLAN | NOT STARTED |
| F15-HANDIN | #37 | P0 | Package reproducible release and academic delivery | F15-P0, F15-EXPERIMENT | NOT STARTED |
| F14-CS | #40 | P0 | [C# / Roslyn analysis, isolated .NET tests and candidate validation](F14-CS.md) | F02-CONTRACT, F06-SANDBOX, F11-VALIDATE | VERIFIED_COMPLETE via [PR #123](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/123) |
| F14-GO | #41 | P0 | [Go analysis, isolated Go tests and candidate validation](F14-GO.md) | F02-CONTRACT, F06-SANDBOX, F11-VALIDATE | VERIFIED_COMPLETE via [PR #129](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/129) |
| F14-CPP | #42 | P0 | [Clang analysis, isolated CTest and native coverage](F14-CPP.md) | F02-CONTRACT, F06-SANDBOX, F11-VALIDATE | VERIFIED_COMPLETE via [PR #132](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/132) |

**Added P0 work:** F14-CS/#40 Roslyn, F14-GO/#41 Go modules/types, F14-CPP/#42 Clang/native build. Each depends on F02-CONTRACT + F06-SANDBOX + F11-VALIDATE. **Release-critical joins:** F14-MIX/#34 waits for Python/JS/TS plus all three new adapters; F15-P0/#35 waits for F13-BASIC + F13-ADV + F07B-LOCAL + F14-MIX. The latter blocks the experiment and final hand-in through existing F15 dependencies.

**Important schedule constraint:** Several historic dates and effort estimates are infeasible to treat as confirmed after seven-language expansion and strictly sequential ownership. They remain archival planning values; a dependency-based reforecast and toolchain availability check are mandatory before confirming delivery feasibility.

## Milestone acceptance, not calendar completion

- **F00–F03:** Approved requirements and V0, reproducible environment, typed contracts, stable job state and safe input.
- **F04–F07B:** Real Java parser/quality/baseline/sandbox, deterministic security, Qwen3-Coder 30B-A3B measured local reviewer.
- **F08–F12:** Two user approvals, context and conflicts, real bounded cloud patch, independent and combined validation.
- **F13–F14:** Before/after dashboard, full HTML/PDF/history, verified Python/JS/TS/C#/Go/C++ and mixed-component capabilities.
- **F15:** E2E acceptance for all seven languages plus actual Qwen3-Coder, frozen failure-inclusive experiment, reproducible first delivery and release review.

Every milestone requires actual task output, focused and integration verification, inspected acceptance evidence and accepted handoff. GitHub CI for governance does not prove product implementation.

## Current transition and release risks

1. Historical transition: PR #38 and #39 have already been merged. Their former open/review requirements are no longer blockers. Current changes must satisfy current approval, CI and safe-merge policy.
2. Fixed assignees in live GitHub issues are historic/transition metadata; removal must be coordinated only after compatible gate and review policy is accepted, without issue or dependency deletion.
3. Both Turkish and English SRS v0.4 are explicitly approved by Burkay on 2026-10-27; do not confuse approval with verified software.
4. Actual local Qwen3-Coder GPU/runtime, C#/.NET, Go and C++/Clang toolchains, and patch-provider API/consent/budget are not verified.
5. New #40–#42 issues and all 69 native dependency edges have been synchronized and audited. Any new graph change must be separately authorized and verified; do not delete live dependencies merely to simplify planning.
6. New mandatory P0 scope may exceed the remaining capacity; schedule feasibility must be reassessed, not disguised by inaccurate progress percentages.

**Current authorized development** — Alperen Enes Yaman (@Yaman-A-E) / F13-BASIC / Issue #30 is the active entry in the task registry. Its accepted native prerequisites are [F12-FINAL #29](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/29) and [F05-QUALITY #15](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/15). Recheck GitHub on every resumed turn.

## Final planning acceptance (2026-10-27)
> **Historical snapshot (2026-10-27):** The following acceptance paragraph records decisions at that date. Statements that the 69-edge graph is pending or Burkay remains active are superseded by the live-state note at the top and subsequent accepted handoffs.

**Approved by:** Burkay Çakar. This roadmap defines all 34 mandatory implementation tasks across the existing six research work packages; every one is P0 and links to current functional/nonfunctional requirements. An audit of the task registry confirms **69 unique, valid directed prerequisite edges, zero missing task references, and no dependency cycle**. All 31 original issues and 54 original live edges are preserved. Exactly 15 new live prerequisite edges and three parent links remain subject to the gated graph synchronization and post-write audit. Start with active F00-PLAN (#8), owner Burkay. F01-GOV (#1) is pre-Genesis governance work, not a completed rotation or authorization to skip F00-PLAN. No second owner begins without accepted handoff.

**Planning capacity warning:** Current registry estimates sum to **436–666 person-hours** for the 34 tasks. These are historical/rough planning figures, NOT actual executed hours and NOT a credible 2027-01-01 completion forecast without staffing and runtime evidence. The one-active-owner rule prohibits parallel implementation; prioritize mandatory prerequisites and reforecast after the real baseline. No mandatory adapter, Qwen3-Coder, negative-path validation or final report can be silently deferred. The next Codex prompt is intentionally NOT generated by this plan-acceptance phase.

**Approval control (updated 2026-11-25, [ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md)):** pull requests follow the GitHub development workflow — repository permissions, the required PR reviews and successful CI. The former single-approver marker `GENESIS-OWNER-APPROVED` (ADR 0004) is no longer required. Checks, Git ancestry, immutable V0 and product acceptance still apply.

## Confirmed rotation transition — 2026-11-02

Previous roadmap snapshots indicating F00-PLAN in progress or new native dependencies pending are historical. After successful full issue-graph audit, Burkay-approved PR #44 merged at `ac321cb43fdea3f6b64bb1631de8daca8cf1d229`; Issue #8 is completed, and `.github/acceptance.json` contains the verified exact-HEAD acceptance. **One rotation turn accepted**: Burkay → **Cafer**, now assigned **F00-V0 / #9**. Next owner Alperen is conditional, not authorized. No other task or requirement is thereby completed. Earlier estimated task dates do not establish executed work.

## F00-V0 accepted handoff and next assignment — 2026-11-04

Cafer explicitly accepted the bounded F00-V0 result and selected Alperen for
F02-CONTRACT / #11 in this chat. PR #45 source
`d923134da4f9f5a2ab55a5f51fbf9415ff717262` merged at
`fdd573286834fe15c1ac1c0d51db4ed9b0015db7`; exact delegated approval and real
PR/main checks are recorded in trusted acceptance #9. This consumes one Cafer
turn, index 1 → 2, keyed by that task/source pair. Current task is Alperen /
F02-CONTRACT; conditional successor is İsmail. The only hard prerequisite of
#11 remains #8; no graph edge or historical estimate was changed.
[Preparation-only handoff](handoffs/F00-V0-to-F02-CONTRACT.md) is supplied; no
next-task code or execution contract has been implemented. Earlier Cafer-active
notes are historical. Dataset NOT_FROZEN; research NOT_RUN; release NOT_READY.
