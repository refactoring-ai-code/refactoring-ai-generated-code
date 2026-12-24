# ADR 0009 — Explicit patch origin and targets for F15-P0

Accepted design under the owner's delegated choice for [#35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35).
Implementation and release verification remain pending.

[ADR 0008](0008-method-scoped-patch-generation.md) requires deterministic file
fixes and a single job naming all affected callables. CIR 1.0.0 requires
model provenance for every candidate and has a single primary target in
its context. A made-up model or a truncated target list would misstate
what happened.

## Decision

Preserve CIR 1.0.0, its existing consumers, snapshots and generated exports.
Use an independently versioned patch job contract with explicit negotiation.
Keep the legacy reader for existing single-target model records. Consumers
that cannot read the new version must reject it before dispatch or approval.
Never downgrade a multi-target or deterministic job to a partial record.
Follow the [version policy](../contracts/SEMANTICS.md) for any wire change.

Bind each job to the owned V0, selection, findings, exact ordered targets
and source hashes. Record one origin per proposal. Model output requires
actual provider and model provenance under [ADR 0007](0007-local-llm-and-approval-authority.md).
A deterministic correction requires a pinned tool, configuration and exact
rule, with no provider call. File fixes must be limited to the reviewed
range. Multi-target work remains atomic. Reject ambiguous or missing
ranges, unapproved paths, signature changes and edits outside the targets.
Keep the existing conflict, retry, individual validation, combined validation
and reporting requirements. Test both reader versions, invalid provenance,
lossless target handling and rejection of unsupported conversions.

## Delivery

[PR #142](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/142)
already merged the initial implementation. Keep #35 assigned and use a
scoped correction PR for the remaining work, with updated delivery evidence
and full applicable checks. No acceptance, task rotation, model spending
permission or change to the immutable test suites follows from this decision.
