# F09-CONTEXT source-bound context builder

[F09-CONTEXT #23](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/23)
implements FR-027 and FR-028 over CIR 1.0.0. Trusted backend code calls
`backend.refactoring.context.build_gate1_context` with an actor, analysis, persisted
selection, selected finding and token limit. An optional counter receives the
exact masked reference payload bytes. This is a read-only worker API.

## Source and approval

The Gate 1 adapter reuses F08's owned V0 verification, immutable finding snapshots
and sealed-suite passing baseline check. In the same read transaction it requires
a refactoring-state run and the persisted selection and approval for the same run,
actor, gate and fingerprint. The analysis identity includes project, version,
analysis, run, source Git revision and manifest SHA-256. The original approval,
finding and frozen test result identities are retained. Malformed persisted selection or baseline evidence fails with a safe storage error.

The original F08 Gate 1 response contains quality metadata and verified tests.
The F04 consumer rebuilds the Java symbol and dependency evidence from a fresh
verified derivative of the same V0. A different scope, file inventory, file digest
or ambiguous symbol cannot establish a target. The narrowest uniquely enclosing
declaration determines the overload from byte-verified scalar coordinates.
The internal CIR catalog adds the derived symbol link to its copy of the selected
location. It preserves the saved selection and complete Finding fingerprint.

The write scope consists of verified, unprotected file identities reached by
the selected finding. The read scope also includes files with relevant declarations
and evidence locations. The caller receives file identities with baseline digests,
plus the original frozen test-result IDs. The protected input policy governs every
write target.

## Context and budget

SymbolIndex and DependencyGraph consume standard CIR locations, symbols and typed
edges. Context includes direct caller and callee links, public signature references,
evidence and model provenance references already present in the graph. For external
symbols or dynamic calls, the internal catalog retains the original unresolved
edge or symbol and its reason. A missing target, independently unverified evidence,
an unresolved dependency or unreviewed effects yields `INCOMPLETE`.

The masked bytes use a fixed set of fields with source digests and one-way hashes
of CIR IDs. Raw source, filenames, signatures, free-text reasons, artifact contents
and model settings stay in the internal catalog or existing restricted stores.
The caller can resolve these references within that trusted boundary. Only a
closed, source-bound package with independent evidence, reviewed effects and a
measured in-budget payload exposes the masked bytes for further work.

The current F04 evidence covers Java call observations. Effects remain unknown
until independently reviewed. The Gate 1 adapter reports effects as `UNKNOWN` and stops
with `INCOMPLETE` even when calls and token usage are known. A trusted internal
caller of the assembler may supply separate, reviewed and target-bound effect
evidence. When multiple approved locations map to different symbols, the builder
retains the affected file and graph references and requests a single resolvable
target under the current CIR contract.

Without a valid token measurement the budget is `UNKNOWN`. Over budget, the
builder returns the measured count and the intact diagnostic references with
`INCOMPLETE`, and withholds the payload. Scope and budget validation use the
existing CIR contracts. The production tokenizer, provider chat template and any
source excerpt construction belong to [the later integration](LOCAL_AI_CONTEXT_PACKAGING.md).

## Reproduction

```sh
uv sync --project backend --locked
mvn -B -q -DskipTests -f backend/language_adapters/java/helper/pom.xml package
uv run --project backend --locked ruff check --config backend/pyproject.toml \
  backend/refactoring/context tests/language_adapters/test_f09_context.py tests/language_adapters/test_f09_gate1.py
uv run --project backend --locked python -m pytest -c backend/pyproject.toml \
  --rootdir . tests/language_adapters/test_f09_context.py tests/language_adapters/test_f09_gate1.py
```

The fixture counter verifies routing and budget behavior deterministically. The
real Java helper test checks overload selection, source caller resolution and
the retained external call. See the [delivery report](../report.md) for local
results and limitations. [PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91) tracks GitHub review and CI.

The SQLite cases exercise actual F08 persistence and the F09 Gate 1 read adapter
with deterministic seal-shaped sandbox evidence. They cover owner isolation,
stale approvals, malformed evidence and the real Java symbol handoff.
