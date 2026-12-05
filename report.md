# F10-PATCH #25 delivery report

F10-PATCH is the active task for Alperen Enes Yaman (@Yaman-A-E), rotation index 2. The working branch is `feature/25-f10-patch` and its verified base is `5043b309fb3e4653e41bae01670118e09f4816f8`. This report records the implementation, real-provider verification and the applicable CI gates. [Issue #25](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/25)

## Baseline

The canonical repository ID is 1391020028. GitHub confirmed the parent #5, open issue #25, its registry assignee and closed dependencies #13, #22 and #24. Their registry states and acceptance records were checked on the pinned base. F09-SCHED task PR #98 and acceptance PR #99 were merged, and their required workflow runs succeeded. The Java pilot on the task merge passed after the initial Maven Central rate limit. The task PR had no submitted independent review at merge. [Pinned predecessor report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/dc474b5664897d048daea38a0dd10208926e14a8/report.md) · [PR #98](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/98) · [PR #99](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/99)

## Implementation and evidence

- `backend/workers/patch_requests.py` loads persisted Gate 1 approval and cloud consent, builds the approved DAG, and dispatches within the provider's slot limit. Existing snapshot materialization and exit checks preserve V0.
- `backend/refactoring/providers/` defines the registry and a Free-plan Groq adapter. `backend/refactoring/patch_manager.py` masks the approved input and admits only independently verified patch files and change metadata. `backend/refactoring/patch_scope.py` parses unified-diff hunks against approved source bytes and derives before/after hashes locally.
- The candidate carries provider provenance and an attempt record. Applicability and behavior remain `UNVERIFIED` until F11-VALIDATE. Transport timeout and HTTP 429 produce separate outcomes without an automatic call or correction retry.

| Acceptance criterion | Result and evidence |
| --- | --- |
| Real provider evidence separate from mocks | LOCAL_VERIFIED. A single authorized Free-plan Groq request returned structured edit lines. The worker produced a one-file unified diff that passed V0, scope and Git apply checks. Earlier flat diff responses were rejected. The last flat response had no hunk header. |
| Schema, path allowlist and scope enforced | LOCAL_VERIFIED. Strict proposal validation, exact alias and V0 hunk checks, file/line/byte caps and generated hash validation ran with synthetic responses. The bounded candidate passed `git apply --check` on a disposable copy. |
| Tests and rules are protected | LOCAL_VERIFIED. Tests cover protected names, rules, frozen or linked identities, invalid paths and mask tampering. The protected repository inputs were compared to the baseline. |
| Timeout and 429 separate from patch retry, with no unapproved spending | LOCAL_VERIFIED on controlled transport. Missing consent, unverified Free-plan configuration and token overflow are rejected before egress. Controlled HTTP 429 and timeout cases ran separately from the live generation test. |

## Local checks

Commands were run in the task worktree based on the pinned SHA, with Windows, CPython 3.13.17, uv 0.13.8 and the unchanged backend lockfile.

| Check | Result |
| --- | --- |
| F10 focused tests | 30 focused cases passed for the structured-hunk revision. The independently selected real Free-plan smoke invocation passed once. |
| Backend and language lint | PASS when run with the respective workflow configurations. The broad combined exploratory invocation had import-classification differences. |
| Governance suite | 89 passed, 2 errors. Windows did not grant symbolic-link creation to the two hygiene fixtures. |
| Backend suite | 40 passed, 1 failed. The existing Windows ZIP fixture normalized the backslash path, and the expected rejection was not observed. |
| Language-adapter suite | 125 passed, 3 failed, 2 setup errors. The failures were in the existing F07A scanner suite. The local Windows run lacked Gitleaks, Semgrep, the offline scanner database and the required no-follow facilities. |
| Frozen/V0 path comparison and Git whitespace check | PASS. The V0, pilot manifests/provenance and frozen test paths matched the pinned baseline. |
| Linux hosted CI and merge CI | The original PR head passed all its checks. The structured-hunk head and its merge require their own checks. |

[Technical notes and reproduction](docs/F10-PATCH.md) · [Task PR #100](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/100)

The live acceptance gate passed with Groq GPT OSS 20B. The operator confirmed the Free plan. The request was 2,557 bytes, with 598 reported prompt tokens and 187 completion tokens. The 207-byte diff had SHA-256 20e361275a1beb10cb065908c3726169f4d90346b55a4d06e45759fdc59cd9ec. The response ID SHA-256 was a78bb16b2fa33747d47a6de703990678ddad98eb14e15eb1cb0ea94d4dd7697b. The fixture verified redaction, recorded Gate 1 and cloud consent, unchanged V0 and Git apply check.

Independent review was requested from İsmail Çevik. GitHub reports zero required approving reviews on main. At this verification snapshot there was no submitted review. Separate acceptance and handoff require the final task PR and merge checks.
