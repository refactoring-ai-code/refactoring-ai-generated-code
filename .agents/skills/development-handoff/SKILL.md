---
name: development-handoff
description: Store and verify the task delivery evidence before the separate acceptance step.
---

Follow the [native workflow](../../../docs/governance/PROJECT_GENESIS_CODEX_NATIVE_PROTOCOL_V3.md). Review scope, protected inputs, actual acceptance/test results, and final diff. Store a substantive, task-specific root report.md and docs/<PLAN-ID>.md in the single task PR; update docs/README.md, PROJECT_STATUS, ROADMAP and README Current state. Report includes task/owner/rotation/branch/baseline, predecessor pinned report, actual delivered files and criteria/evidence/results, test commands/counts/skips, protected integrity, failures/fixes, remaining risks and conditional handoff. Link the PR rather than inventing future SHAs. Verify required PR/main CI on the actual merged revision and stop. Under the separate closure TXT, verify both pinned reports and the current status documents before appending acceptance and advancing rotation exactly once. If reports are absent or incorrect, block acceptance until an authorized evidence-based correction is merged. Do not start the next task.
