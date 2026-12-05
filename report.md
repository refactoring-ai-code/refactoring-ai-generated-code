# F10-PATCH #25 delivery report

F10-PATCH is the active task for Alperen Enes Yaman (@Yaman-A-E), rotation index 2. The working branch is `feature/25-f10-patch` and its verified base is `5043b309fb3e4653e41bae01670118e09f4816f8`. This draft records the implementation and the remaining provider acceptance gate. [Issue #25](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/25)

## Baseline

The canonical repository ID is 1391020028. GitHub confirmed the parent #5, open issue #25, its registry assignee and closed dependencies #13, #22 and #24. Their registry states and acceptance records were checked on the pinned base. F09-SCHED task PR #98 and acceptance PR #99 were merged, and their required workflow runs succeeded. The Java pilot on the task merge passed after the initial Maven Central rate limit. The task PR had no submitted independent review at merge. [Pinned predecessor report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dc474b5664897d048daea38a0dd10208926e14a8/report.md) · [PR #98](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/98) · [PR #99](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/99)

## Implementation and evidence

- `backend/workers/patch_requests.py` loads persisted Gate 1 approval and cloud consent, builds the approved DAG, and dispatches within the provider's slot limit. Existing snapshot materialization and exit checks preserve V0.
- `backend/refactoring/providers/` defines the registry and a Free-plan Groq adapter. `backend/refactoring/patch_manager.py` masks the approved input and admits only independently verified patch files and change metadata. `backend/refactoring/patch_scope.py` parses unified-diff hunks against approved source bytes and derives before/after hashes locally.
- The candidate carries provider provenance and an attempt record. Applicability and behavior remain `UNVERIFIED` until F11-VALIDATE. Transport timeout and HTTP 429 produce separate outcomes without an automatic call or correction retry.

| Acceptance criterion | Result and evidence |
| --- | --- |
| Real provider evidence separate from mocks | BLOCKED. The last two real Groq tests obtained responses but rejected the diff. The final response contained one file header and zero unified-diff hunk headers. The first run failed before a usable diagnostic was recorded. The operator confirmed the Free plan and authorized each additional call separately. |
| Schema, path allowlist and scope enforced | LOCAL_VERIFIED. Strict proposal validation, exact alias and V0 hunk checks, file/line/byte caps and generated hash validation ran with synthetic responses. The bounded candidate passed `git apply --check` on a disposable copy. |
| Tests and rules are protected | LOCAL_VERIFIED. Tests cover protected names, rules, frozen or linked identities, invalid paths and mask tampering. The protected repository inputs were compared to the baseline. |
| Timeout and 429 separate from patch retry, with no unapproved spending | LOCAL_VERIFIED on controlled transport. Missing consent, unverified Free-plan configuration and token overflow are rejected before egress. Controlled HTTP 429 and timeout cases ran separately from the live generation test. |

## Local checks

Commands were run in the task worktree based on the pinned SHA, with Windows, CPython 3.13.17, uv 0.13.8 and the unchanged backend lockfile.

| Check | Result |
| --- | --- |
| F10 focused tests | 26 cases passed as part of the language suite. Only the explicitly selected Groq smoke invocation replaces the fake transport. |
| Backend and language lint | PASS when run with the respective workflow configurations. The broad combined exploratory invocation had import-classification differences. |
| Governance suite | 89 passed, 2 errors. Windows did not grant symbolic-link creation to the two hygiene fixtures. |
| Backend suite | 40 passed, 1 failed. The existing Windows ZIP fixture normalized the backslash path, and the expected rejection was not observed. |
| Language-adapter suite | 125 passed, 3 failed, 2 setup errors. The failures were in the existing F07A scanner suite. The local Windows run lacked Gitleaks, Semgrep, the offline scanner database and the required no-follow facilities. |
| Frozen/V0 path comparison and Git whitespace check | PASS. The V0, pilot manifests/provenance and frozen test paths matched the pinned baseline. |
| Linux hosted CI and merge CI | Pending task PR checks. No task merge has been performed. |

[Technical notes and reproduction](docs/F10-PATCH.md) · [Task branch and pull-request comparison](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/compare/main...feature/25-f10-patch)

The task requires a real masked response that passes scope admission before the task PR can merge. Separate acceptance, issue closure, rotation and the next prompt depend on that gate and the required PR and main checks. The registry continues to assign #25 to the current owner.
