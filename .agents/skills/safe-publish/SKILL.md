---
name: safe-publish
description: Publish a Project Genesis feature branch through normal GitHub checks.
---

Verify repository identity, current main, diff scope and local results. With explicit developer authorization, push the feature branch and open ONE task PR containing all implementation, tests and delivery documents. Corrections use the same PR. Verify final PR checks and required reviews, merge only when eligible and authorized, and verify the actual merge/main CI. If the startup authorization includes handoff, continue directly to the separate acceptance PR and issue updates. Reuse verified GitHub state after a manual merge or interruption. Do not bypass protection. Follow the
[GitHub workflow](../../../docs/governance/PROJECT_GENESIS_CODEX_NATIVE_PROTOCOL_V3.md).
