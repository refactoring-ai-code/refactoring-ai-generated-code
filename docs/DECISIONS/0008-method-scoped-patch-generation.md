# ADR 0008 — Method-scoped patch generation

**Decision date:** 2026-12-20
**Status:** ACCEPTED — recorded by Alperen Enes Yaman (@Yaman-A-E)
**Refines:** [Architecture](../ARCHITECTURE.md) (context and patch orchestration), [ADR 0007](0007-local-llm-and-approval-authority.md) (unchanged: cloud refactoring providers, at most six parallel jobs)
**Requirements:** no SRS text change. The rules below stay inside FR-027, FR-028, FR-031, FR-033, FR-034, FR-036 and FR-045.
**Task registry:** amends the scope of the not-started [F15-P0 #35](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/35) and [F15-EXPERIMENT #36](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/36). The 34-task / 69-edge graph, the rotation and all acceptance records are unchanged.

## Context

The product creates one job per selected finding. [F09-CONTEXT](../F09-CONTEXT.md) builds a bounded context around the target symbol, and [F10-PATCH](../F10-PATCH.md) admits a unified diff whose scope is checked at file level. Inside an allowed file the provider can therefore rewrite any line.

A team prototype outside this repository (Java, local Qwen3-Coder 30B-A3B) compared two ways to fix the same findings:

- **Whole file:** the model receives the file and all findings and returns the complete file.
- **Method by method:** the model receives one method and only its findings and returns only that method. The signature is taken from the original. A method that gets worse is reverted.

Both variants were checked with the same differential test, which gives the same generated inputs to the old and the new code and compares results, exceptions, state and output. Each size was run three times. The table shows the averages:

| File | Findings solved (whole file → method) | Methods broken | Compiles | Time |
|---|---|---|---|---|
| 170 lines | 22 → 28 of 28 | 2 → 0 | 3/3 → 3/3 | 57 s → 38 s |
| 500 lines | 51 → 54 of 54 | 2 → 0 | 3/3 → 3/3 | 132 s → 81 s |
| 1000 lines | 102 → 117 of 119 | 6 → 0 | 0/3 → 3/3 | 245 s → 187 s |

For 1000 lines the whole-file output did not compile because it lacked an import. The import was added by hand only to count the broken methods.

**Limits.** The files were written by the team, the prompts were tuned on them, one model was used, and it ran locally instead of through a cloud provider. These results motivate the decision. They are not product evidence. The product must measure its own results (F15-P0, F15-EXPERIMENT).

## Decision

1. **Unit of work.** A patch job targets one *unit*: one method, function or constructor, resolved from the language adapter's CIR symbol and its V0 source range. All Gate 1 findings inside the same unit form one job. Different units are different jobs. The conflict DAG and the six-job limit (FR-029, FR-030) are unchanged, so jobs that write the same file keep their ordering edges.
2. **Provider request and response.** The provider receives the bounded context package (FR-027, FR-028) and the source of the target unit only. It returns the complete replacement of that unit. The backend, not the model, builds the unified diff from V0 and the replacement. The existing schema, diff, whitelist and protected-path checks (FR-031, FR-033) apply to that diff.
3. **Strict unit boundary.** The candidate is rejected before validation if it changes any line outside the unit's V0 range, changes the name, parameters, return type, modifiers, annotations or visibility, or adds or removes a declaration. A rejection counts as an attempt (FR-036).
4. **Findings outside a unit.** For imports, fields and other file-level findings, a deterministic tool fix with an exact rule (for example, removal of an unused import) is applied without a model as its own job, with the same validation. Otherwise the existing bounded hunk path is used with the smallest range, and the job is marked as file level. A finding that spans several units creates one job that names every unit. A whole-file rewrite request is never sent.
5. **Missing ranges.** If an adapter cannot resolve a unit range, the job is `CONTEXT_REQUIRED` (FR-028). It is never silently widened to the whole file.
6. **Validation and retry.** Each unit job runs the existing candidate validation (FR-034, FR-035): build, frozen tests, target finding, coverage and security. A unit that fails or does not improve its target stays at V0 and is not offered at Gate 2. The other units continue. The budget of one proposal plus two corrections applies per unit job, and the feedback names the failed check.
7. **Approval, combination and report.** Gate 2 lists accepted patches per unit. Combination on a fresh V0 and the combined validation are unchanged (FR-039, FR-040). Reports show per-unit outcomes (solved, rejected, kept at V0, still open) with denominators. They make no behavior-equivalence claim beyond the executed tests.
8. **Contracts.** Use the existing CIR, attempt and patch records with their location IDs. A new contract field or semantic change needs a separate decision before implementation.

## Consequences

- At main `ec05e49`, the patch path (`RetryRequests`, `PatchManager`, `CandidateValidator`) is called only by tests. No product API or worker starts patch jobs between Gate 1 and Gate 2. F15-P0 previously allowed only `tests/` and `docs/`, so no remaining task could make FR-045 (real upload-to-ZIP) reachable.
- **F15-P0 #35** therefore implements the method-scoped patch path and connects the existing stages in the product API and worker. Its acceptance now also covers the unit boundary and per-unit outcomes. Its allowed paths add the existing refactoring, worker, API, candidate-validation, storage-migration and frontend paths.
- **F15-EXPERIMENT #36** reports per-unit outcomes. If resources allow, it adds whole-file versus method-scoped as a labeled extra condition.
- **F14-MIX #34** (active) and **F15-HANDIN #37** are unchanged. No task or dependency is added because the 34-task / 69-edge graph is a verified invariant.
