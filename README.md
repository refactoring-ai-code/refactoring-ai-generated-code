# Secure Refactoring of AI-Generated Code

**Current state (F15-HANDIN #37)** — [Paired study](docs/F15-EXPERIMENT.md) completed 108/108 local executions across 18 Python functions. Median speedup was 1.245× with two workers. Most findings concerned missing docstrings. [Cloud validation](docs/CLOUD-155.md) is separate. 33 of 34 tasks are accepted. [#36](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/162) is verified. The final task [#37](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/37) is assigned to İsmail Çevik (ismail-cevik) for reproducibility, demo and academic delivery. Release approval remains pending. Earlier entries are historical.

> **F15-P0 update (#156)** — [Local and mixed verification](docs/DECISIONS/0011-local-mixed-delivery.md) requires a single eight-root ZIP and both approvals. [Cloud matrix #155](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/155) remains required before release. Earlier progress entries describe prior runs.

Engineering Design II — Ankara Bilim University. A planned multilingual platform for improving AI-generated code with controlled patches, reproducible analysis, isolated validation and two explicit product approvals.

**Historical state (2026-12-28)** 31 of 34 tasks are accepted. [PR #148](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/148) passed the merged 121-case Linux check. The [three-root preview](docs/DECISIONS/0010-mixed-snapshot-verification.md) is under local review. [F15-P0 #35](docs/F15-P0.md) remains blocked. A [single local Linux run](tests/e2e/f15-p0/linux-121.json) passed all 121 cases with zero skips, including seven synthetic product scenarios and four [two-job approval checks](docs/F15-P0.md#two-job-approval-checks) with simulated tools. Live patch evidence is incomplete and the mixed project has no approved combined release profile.

The project has a Docker development environment, CIR/API contracts, a workflow state machine and queue, authenticated source intake with immutable V0, Java parsing, symbols and quality analysis, and an Issue Explorer with live and fixture modes. [F06-TESTS #17](docs/F06-TESTS.md) verified the Java pilot's frozen tests and line coverage in the isolated worker. [F07A-SCAN #18](docs/F07A-SCAN.md) is accepted for deterministic security scanning and redaction. [F08-INTEGRATE #22](docs/F08-INTEGRATE.md) is accepted after delivery of source-bound Gate 1 selections and verified Java pilot baseline evidence. [F09-CONTEXT #23](docs/F09-CONTEXT.md) is accepted after its Context Builder merged in [PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91). [F07B-PILOT #19](docs/F07B-PILOT.md) was accepted using the archived RX 9070 XT results under a developer-approved exception. Live pilot measurement remains NOT_RUN. [F09-SCHED #24](docs/F09-SCHED.md) is accepted after [PR #98](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/98) delivered the conflict DAG and six-job scheduler. [F11-VALIDATE #26](docs/F11-VALIDATE.md) is accepted after [PR #102](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/102) and passing Linux sandbox and backend checks. [F11-RETRY #27](docs/F11-RETRY.md) is accepted after [PR #104](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/104) passed Linux sandbox and backend checks. [F12-REVIEW #28](docs/F12-REVIEW.md) is accepted after [PR #106](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/106) passed PR and main checks. [F12-FINAL #29](docs/F12-FINAL.md) is accepted after [PR #108](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/108) passed real Java regression, quality and security checks and verified owner-only ZIP download. [F13-BASIC #30](docs/F13-BASIC.md) is accepted after [PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112) verified the owner History view, evidence-linked HTML and real Java before/after results. [F13-ADV #31](docs/F13-ADV.md) is accepted after [PR #114](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/114) verified PDF parity, ZIP retry safety and retention against the real Java run. [F14-PY #32](docs/F14-PY.md) is accepted after [PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117) verified Python analysis, isolated pytest and coverage.py evidence, and Java regression. [F14-JSTS #33](docs/F14-JSTS.md) is accepted after [PR #120](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120) verified JavaScript and TypeScript analysis, isolated tests, coverage and regression evidence. [F14-GO #41](docs/F14-GO.md) is accepted after [PR #129](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/129) verified module-scoped Go analysis, isolated build, vet, tests and coverage, and both candidate decisions. [F14-CPP #42](docs/F14-CPP.md) is accepted with verified Clang analysis, CTest, LLVM coverage and both candidate decisions. [F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/34) is accepted via [task PR #137](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137). Burkay Çakar (@cakarburkayy) owns [F15-P0 #35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35). Groq model discovery is documented in [resource readiness](docs/DECISIONS/LOCAL_AI_RESOURCE_READINESS_2026-12-02.md) and commercial model evaluation remains pending. [F07B-LOCAL #20](docs/F07B-LOCAL.md) is accepted with the live RTX 4070 structured benchmark and the two-reviewer, 30-case evaluation. [F10-PATCH #25](docs/F10-PATCH.md) is accepted after [PR #100](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100) and verified real Groq patch generation. [F14-CS #40](docs/F14-CS.md) is accepted after [PR #123](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/123) verified Roslyn, isolated .NET build, xUnit, Coverlet, and passing and rejected candidates. The remaining language-adapter acceptance work is tracked in the roadmap. Release remains NOT_READY. The 2026-11-25 decisions are recorded in [ADR 0007](docs/DECISIONS/0007-local-llm-and-approval-authority.md). See [actual status](docs/PROJECT_STATUS.md). [ADR 0008](docs/DECISIONS/0008-method-scoped-patch-generation.md) (2026-12-20) makes patch generation method-scoped; F15-P0 #35 implements it and connects the product runtime from Gate 1 to the final ZIP.

**Final course deadline: 2027-01-01; time unspecified.** All owner-approved Python/JS/TS, Qwen3-Coder, HTML/PDF and core refactoring capabilities are mandatory first-delivery P0; historical P1 schedule must be replanned. TÜBİTAK eligibility/application and advisors are separate, unverified decisions.

| Member | GitHub | Domain expertise (not fixed implementation assignment) |
|---|---|---|
| Cafer Tayyar Kılınç | @caferkilinc | Team Leader, FastAPI orchestrator, contracts, storage, integration |
| İsmail Çevik | @ismail-cevik | Sandbox, baseline tests, candidate/combined validation, QA |
| Alperen Enes Yaman | @Yaman-A-E | Local AI, context/conflict DAG, parallel refactoring, providers/retry |
| Burkay Çakar | @cakarburkayy | Language adapters, quality and deterministic security analysis |
| Taha Uğur Toyran | @tahaugurtoyran | Frontend, approval/diff screens, reporting/history, delivery demo |

The repository is `refactoring-ai-code/refactoring-ai-generated-code` (transferred from `caferkilinc`, same repository ID). On 2026-11-27 all five accounts had the Admin repository role.

## Scope

First-delivery P0: Java, Python, JavaScript, TypeScript, C#, Go and C++ (including mixed projects), real local Qwen3-Coder 30B-A3B, deterministic security, immutable V0, both user approvals, bounded real-provider refactoring, isolated candidate and combined verification, final ZIP, evidence-based HTML/PDF reports and history. C#/Go/C++ are also mandatory P0 first-delivery requirements per the owner decision on 2026-10-27, requiring real build/test/coverage/patch evidence. Lack of required GPU/provider access blocks release rather than becoming a fabricated PASS.

FastAPI/Redis/workers/storage and React/TypeScript/Monaco are planned components. No completed platform or measured improvement rate is claimed here. M3/macOS is a development environment; CUDA inference needs a separately verified GPU runtime.

## Working together

Start with [CONTRIBUTING](CONTRIBUTING.md), [team workflow](docs/TEAM_WORKFLOW.md) and the [GitHub development workflow](docs/governance/PROJECT_GENESIS_CODEX_NATIVE_PROTOCOL_V3.md). One authorized developer implements the registered task on a numbered topic branch. `main` is the integration branch. Private academic DOCX, raw user uploads and credentials stay outside this public repository.

- [Project board](https://github.com/users/caferkilinc/projects/1) (historical personal board from before the repository transfer; access not re-verified)
- [SRS Türkçe](docs/SRS.md) and [SRS English](docs/SRS_EN.md) (v0.4.0 approved 2026-10-27; v0.4.1 amendment by ADR 0007)
- [Architecture](docs/ARCHITECTURE.md) and [decisions](docs/DECISIONS/0001-scope-and-governance.md)
- [Roadmap and all 34 tasks](docs/DEVELOPMENT_ROADMAP.md)
- [Dependencies and gate](docs/DEPENDENCY_MANAGEMENT.md)
- [Weekly effort model](docs/TEAM_WORKLOAD.md)
- [Developer preflight and development workflow](docs/TEAM_WORKFLOW.md)

Governance verification (Python standard library, no dependencies):

```sh
python3 -m unittest discover -s tests/governance -v
python3 scripts/governance/check_docs.py
python3 scripts/governance/security_check.py
```

These checks validate development infrastructure. They do not demonstrate product validation or research experiment success.


## Approved architecture and development state

The approved target is the v2.0 modular secure-refactoring pipeline, including immutable V0, per-language analysis, deterministic security + local Qwen3-Coder 30B-A3B, two user approval gates, bounded context/cloud LLM patching, individual and combined validation, all seven languages, and measured ZIP/HTML/PDF/history. Only the accepted tasks listed above are implemented; the remaining product capabilities are not yet proven. See [TR SRS](docs/SRS.md), [EN SRS](docs/SRS_EN.md), [architecture](docs/ARCHITECTURE.md), and [roadmap](docs/DEVELOPMENT_ROADMAP.md).

Implementation ownership rotates one at a time: **Burkay → Cafer → Alperen Enes Yaman → İsmail → Taha Uğur Toyran → repeat**, after evidence-based handoff acceptance. The current owner and task are recorded in `.github/task-plan.json`. `main` is the integration branch; pull requests follow the GitHub development workflow (repository permissions, required reviews and successful CI). Model hardware and cloud provider budget are requested but not yet verified.

The task graph has 34 tasks and 69 dependency edges (the 31 original issues and 54 original edges are preserved), verified on GitHub on 2026-10-27.

### Decision history
PR #38 (pre-Genesis governance bootstrap) was merged on 2026-10-27 and consumed no rotation turn. The former single-final-approver rule ([ADR 0004](docs/DECISIONS/0004-sole-owner-approval.md)) was retired by [ADR 0007](docs/DECISIONS/0007-local-llm-and-approval-authority.md) on 2026-11-25.
