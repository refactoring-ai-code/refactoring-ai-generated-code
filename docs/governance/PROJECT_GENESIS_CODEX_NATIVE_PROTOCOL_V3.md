# Project Genesis v3.2 — GitHub development, task delivery and handoff

**ACTIVE — sole execution, publication, closure and master-prompt policy.** The filename remains V3 for existing links. The Orchestrator v2/v2.1 master-prompt and migration/locking procedures are fully retired, including their source-audit certificate and repeated next-prompt instructions. Do not load or follow them as operational policy. Product scope, approved SRS v0.4.1, architecture, ADR 0007, 34-task/69-edge graph, five-person rotation, immutable V0/frozen tests and both product approval gates remain unchanged. Governance maintenance consumes no product turn.

## 1. One authorization for task delivery and handoff

1. Run GENESIS-GIT-SYNC-006 (or a compatible fresh-clone TXT). Verify and report the new canonical checkout. The clone step has its own scope.
2. In the verified workspace, the developer sends the task master prompt and explicitly authorizes the entire registered task, including publication, merge and handoff. That grant covers implementation, tests, commit/push, one task PR, the review request, its merge, one separate acceptance PR and its merge, closure of the completed issue, assignment of the next eligible issue and creation of that developer's master prompt.
3. Codex owns those actions through completion. After the task PR merges and applicable main CI passes, proceed directly to §4 under the same grant. Open the separate acceptance PR yourself. After its verified merge, close and assign the issues, prepare the next prompt and stop.

Use normal GitHub permissions and honor branch protection. Request independent review once on the task PR and record the actual state at merge. A missing approving review blocks merge only when an applicable GitHub or explicit owner rule requires one. Record outstanding requests as such. An active, applicable change request must be resolved. Keep the technical CI and review decisions separate.

Resume from the verified GitHub state after interruption or a manual merge. Reuse the existing branch, task PR and acceptance PR. If acceptance is already merged for the same task head, complete any outstanding issue updates or prompt preparation without advancing rotation again. Continue polling while CI is pending. For a confirmed transient failure, attempt one bounded retry when available. A required failed or missing check, conflicting evidence, unavailable permission or changed scope is a concrete blocker. Explain the exact blocker and evidence.

An authorization limited to delivery ends after task merge and main CI. The closure TXT is a recovery entry point when closure authority was not included at the start or the work is resumed separately. Reuse an explicit, unchanged authorization. Confirm consequential changes to authority, scope, cost or security.

## 2. Source selection and previous developer evidence

Pin current canonical main and verify repository ID 1391020028, active task/owner, native prerequisite edges, relevant acceptance records, approved baseline and worktree. Use [AGENTS.md](../../AGENTS.md) and this policy, not chat memory or legacy issue owner/status text. A closed issue alone does not demonstrate acceptance: every hard prerequisite must be VERIFIED_COMPLETE and have its trusted acceptance record with merged PR and CI evidence. Only one authorized product developer is active. Do not alter historical records.

For both handoff preparation and implementation, the immediate predecessor's commit-pinned report.md, technical report, task PR, relevant commit/push history, PR head/base/merge, PR and main CI, acceptance PR/record, review state and task-relevant failures/fixes are mandatory. Inspect the actual changed-file summary and confirm the relevant acceptance tests executed without unexpected skips. Inspect targeted logs for failures, skips, missing proof or suspicious outcomes; successful check summaries and evidence links suffice otherwise. Reconcile direct prerequisites using the registry, native graph, acceptance records and trusted checks. Do not routinely re-audit every historical PR or entire CI log. A push is evidenced by published commit/branch/PR records; do not claim unavailable push-event details.

Read only task-specific sources: one approved SRS language (TR by default) and relevant traceability FR/NFR/state sections; EN only to resolve ambiguity; affected architecture/ADR/contracts, source/test entry points and actual relevant CI/manifests. Load only applicable skills. Inspect dependencies outside write scope when necessary, not the entire repository. Query lockfile versions rather than dumping full lockfiles. Preparation identifies scope/requirements/known integration risks; detailed design belongs to the executor. Reuse already verified unchanged sources in the same session; re-read only on relevant changes, missing context or a real discrepancy. A new executor independently verifies authority, baseline and predecessor evidence without duplicating a full source audit.

Record one pinned main SHA, relevant source paths/sections, prerequisite and predecessor evidence, and unresolved discrepancies. No per-file blob-SHA inventory in prompts or duplicate full certificates. Preserve actual revision and check provenance; a missing critical source or unsafe inconsistency prevents authorization. If main moves, reconcile relevant differences, never assume old task authority still holds.

## 3. One task PR: scope, tests and mandatory handoff documents

Use the trusted task registry's objective, deliverable, allowed_paths, required_checks and acceptance criteria. A task may read other paths but may not write outside scope. The common delivery paths allowed by the trusted path gate are report.md, docs/<PLAN-ID>.md, docs/README.md, docs/PROJECT_STATUS.md, docs/DEVELOPMENT_ROADMAP.md and README.md (only its Current state paragraph). Preserve governance files, old acceptance records, V0, original AI code, frozen suites/manifests/evidence, fixtures and deterministic exports. No broadening the task to unrelated refactors. F08-INTEGRATE's added paths authorize only necessary API wiring, persistent selection/idempotency, additive migration, real integration tests and runtime packaging; no contract semantic change, frozen-data edit, sandbox weakening or new external service. Existing migrations remain immutable; a new migration must preserve existing data.

During implementation use focused tests; before final delivery run all applicable mandatory task/local checks, including governance, documentation, security, frozen integrity and diff checks as applicable. Use actual CI/manifests to determine test collection and run real acceptance scenarios. Reuse evidence for the same relevant input/command/environment/revision only when still valid; rerun affected checks after changes. Keep full logs in appropriate local evidence/artifacts, summarize successes (command, environment, revision, exit status, counts/skips), inspect errors in detail. Never substitute mocks for required real evidence or skip required hosted PR/main CI. Record PASS/FAIL/NOT_RUN/BLOCKED/NOT_APPLICABLE; LOCAL_VERIFIED, HOSTED_VERIFIED and HANDOFF_ACCEPTED are separate. Verify required checks on final PR head or documented synthetic merge checkout, including applicable branch protection and changed-path jobs; after merge verify applicable main checks on actual merge SHA. A missing or unexpectedly skipped required check is not a PASS. One bounded retry of proven transient hosted infrastructure failure is permitted.

Every registered task's final PR must contain its own changed report.md and docs/<PLAN-ID>.md. The trusted dependency audit checks their presence for a non-draft product PR. Also update docs/README.md with the technical-report link, PROJECT_STATUS.md live note and dated entry, ROADMAP live status and task row, and root README Current state. Verify all six are correct in the delivered revision. Task PR records implementation delivered/acceptance pending, not accepted or new active owner. Do not write the current task's acceptance or rotation into the task PR.

The root report is mandatory, substantive, and identifies the correct Plan ID/issue, developer, rotation, branch, baseline, prerequisites and prior pinned report. Include actual delivered components/file paths/behavior, every acceptance criterion with evidence/result, local command/environment/test counts/skips, protected-input integrity, problems and fixes, unresolved limitations, task PR reference and conditional handoff. Technical report describes task-specific implementation and reproducible evidence. Never invent future head/merge/CI SHAs or embed a commit's own SHA in its contents; record pending hosted outcomes with PR links, then record actual head/merge/check URLs in acceptance. A draft/stale/empty report is not sufficient. Store both reports in the task PR, not only in chat.

## 4. Separate acceptance and rotation

Verify the task PR really merged to canonical main, its final head and merge SHA, actual required hosted checks, scope, completed criteria and the report/technical report at that exact merged revision. Confirm both are in the task diff, identify the right task and contain meaningful evidence, and all status documents are current. Read the actual reports. If absent or incorrect, do not accept or advance rotation; an explicitly authorized report-only correction PR may supply the missing real evidence, with its own pinned revision/link in the new acceptance record. Never use documentation repair to turn a failed product criterion into PASS.

A merged product PR with an unavailable original dependency audit may use the
read-only Task dependency audit workflow dispatched on canonical main. Supply
the PR number, actual final head and actual merge SHA. Verify that the
merged-task-dependency-audit job passed on the trusted workflow, with matching
base/head/merge in its output. It checks the original base registry, scope,
prerequisites, merge ancestry, and the required task and pilot checks on the
head and merge. Keep the original run result and the recovery run URL in the
acceptance evidence. The recovery is for an already merged PR. For an open PR,
use the regular task-dependency-audit check required by merge policy. This job
runs read-only on the exact main base supplied by GitHub and runs only that
base's audit code. Continue
to verify every other applicable hosted check and the delivery reports.


From current main open a separate chore/1-accept-<plan-id> PR. Append one acceptance record under issue number in .github/acceptance.json (task PR number, exact head_sha, ci_sha = actual task merge, HTTPS issue/PR/PR checks/main checks/commit-pinned report.md and technical report/Actions evidence URLs). Preserve existing entries byte-for-byte in meaning. Mark completed task VERIFIED_COMPLETE; select the first NOT STARTED task in registry order with all hard prerequisites VERIFIED_COMPLETE plus trusted acceptance and matching native dependencies, and an open issue. Skip BLOCKED/ASSIGNED/VERIFIED_COMPLETE; if an eligible issue is closed or inconsistent, reconcile by explicit maintenance before selection. After independent resource evidence and authorization a BLOCKED task may be returned to NOT STARTED in a separate governance update; resource readiness is not acceptance. Advance rotation once modulo the existing five-member sequence; set active task/owner, next_owner_if_accepted, last_confirmed_task_id, last_confirmed_commit, last_accepted_handoff_key (PLAN-ID:PR_HEAD), handoff_confirmed=false and factual note. Set next task ASSIGNED. No other task, graph, dates, repository field or acceptance-history edits. Update PROJECT_STATUS, ROADMAP and README Current state to accepted/current assignment. Use related governance/docs/security/integrity checks and required hosted checks, not unrelated repeat product tests. Verify authorized merge and main CI. Only then close the completed issue if necessary and assign the next issue to the new active owner with authorization. An identical already accepted handoff key cannot consume another turn; reconcile the existing state instead. No acceptance until the record PR is merged and verified.

### Last task in the approved plan

When F15-HANDIN #37 completes the entire plan, the separate acceptance PR
must still preserve historical evidence and record the task head, merge and
handoff key. Require every registered task to be VERIFIED_COMPLETE with a
matching acceptance entry. Advance the rotation index once for this unique
key and leave handoff_confirmed false. Set active_task_plan_id, active_owner
and next_owner_if_accepted explicitly to null. The index records the rotation
only and does not assign work. A blocked or unfinished task prevents this
transition. After the acceptance merge and main checks, close #37 as
completed, verify the final state and stop without an assignment or new
master prompt. Technical completion grants no release or submission authority.

## 5. Next master prompt

On verified current main, verify the acceptance record, registry and current status docs, actual issue assignment/state and native prerequisites. Generate ONE Turkish task-specific prompt (target 80–120 lines, longer only when needed). Include repository/ID, pinned main, issue/task/owner/branch, previous pinned reports, PR/push/CI/acceptance evidence and unresolved issues; exact objective, deliverable, allowed_paths, acceptance and required_checks; relevant FR/NFR/architecture/contracts/ADR pointers; start conditions, protected scope, focused/final tests and log policy; one task PR including all six delivery docs; one explicit authorization for publication through handoff, verified CI and STOP after the next prompt. Use this active policy by reference, not duplicated text. Use [the task prompt template](GENESIS_TASK_EXECUTION_TEMPLATE_TR.txt) and the [closure recovery TXT](master_hazirlama-v2.1.txt) for a separately authorized resume. Do not include retired Orchestrator instructions or generate a second full audit certificate. No executable prompt if critical authority or evidence remains unverified.

## 6. Historical policy

[PR #49](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/49) integrated the former v3 implementation at 2f9e05e0df886b250a690122b3369a45fee3fe96. The [migration reports](../reports/MIG-05.md), [retired v2.1 pointer](PROJECT_GENESIS_ORCHESTRATOR_PROTOCOL_V2_1.md), dated approvals and legacy locking instructions remain historical only. [ADR 0007](../DECISIONS/0007-local-llm-and-approval-authority.md) retired the single-final-approver marker; product behavior still follows [TR SRS](../SRS.md), [EN SRS](../SRS_EN.md) and [architecture](../ARCHITECTURE.md). No history or product rotation is rewritten by this maintenance.
