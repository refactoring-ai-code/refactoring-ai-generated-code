# F10-PATCH provider and patch scope

[Issue #25](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/25) implements FR-031 through FR-033 with the existing [Gate 1](F08-INTEGRATE.md), [context builder](F09-CONTEXT.md) and [scheduler](F09-SCHED.md).

## Worker contract

A trusted backend dispatcher uses `backend.workers.patch_requests.PatchRequests` with a `ProviderRegistry` and an operator-bound `Egress` policy. Each `PatchRequest` names the actor, analysis and selection. The worker reuses the persisted owner and Gate 1 checks, confirms the cloud-transmission consent for that version, and builds the DAG from the approved V0. Separate reviewed side-effect evidence and a measured context remain prerequisites for dispatch. Groq uses one slot inside the scheduler's existing maximum of six. Each job reads a disposable, source-verified copy and returns a result without writing to it.

The request replaces paths with per-job aliases and sends only in-scope source. Reviewed line masks, Gitleaks locations and conservative sensitive-line detection are applied before serialization. Unresolved sensitive locations and unavailable approved inputs stop dispatch. The Groq adapter permits only the fixed HTTPS endpoint and model, with no redirect, automatic retry or provider tools. Free-plan confirmation is a trusted operator setting tied to the local credential. The adapter checks a conservative UTF-8 byte bound for the serialized byte-token request with framing reserve, caps completion tokens and checks reported usage. The bound is distinct from the provider's observed token count. [Groq API reference](https://console.groq.com/docs/api-reference) · [Structured outputs](https://console.groq.com/docs/structured-outputs) · [Billing documentation](https://console.groq.com/docs/billing-faqs)

## Admission

The Groq response schema requires an explanation and a first edit with a file alias, original start line, original lines and replacement lines. Additional edits can extend the patch. The adapter computes the unified-diff counts and offsets locally. The common provider proposal carries the rendered diff and explanation. A patch can modify an existing approved source file. The parser verifies aliased old and new file headers, hunk ranges, counts and exact baseline lines. It canonicalizes supported diff formatting and supplies the verified unchanged context needed by Git for interior hunks. Masked context can be omitted from the canonical output when it is unchanged and lies outside the edited span. The parser rejects changes to masked lines, protected or frozen paths, non-source files, renames, adds, deletes, mode changes and oversized diffs. UTF-8 sources must have consistent LF or CRLF endings and a final newline.

The worker derives real repository paths, file identities, hashes and provenance from trusted state or observed provider metadata. Candidate applicability, quality and behavior require separate validation. Timeout and rate-limit results preserve their safe category, and HTTP 429 may carry `Retry-After`. A rejected job blocks an explicit prerequisite chain. Durable correction accounting belongs to #27.

## Verification

The regular tests use no cloud calls.

```sh
uv sync --project backend --locked
mvn -B -q -DskipTests -f backend/language_adapters/java/helper/pom.xml package
uv run --project backend --locked python -m pytest -q -c backend/pyproject.toml \
  --rootdir . tests/language_adapters/test_f10_patch.py
```

One selected test can use the real transport after the operator confirms a Free-plan organization and places its credential in the local environment. The opt-in run supplies synthetic Java and verifies redaction before the call. It reports only usage, hashes and safe validation metadata.

```sh
GENESIS_F10_GROQ_SMOKE=1 uv run --project backend --locked python -m pytest -q -s \
  --tb=short -c backend/pyproject.toml --rootdir . \
  tests/language_adapters/test_f10_patch.py::test_groq_candidate
```

On 2026-12-05 the last two flat-format Groq responses reached patch admission and returned `INVALID_PATCH`. The last flat-format response had one file header and no hunk headers. The structured-hunk follow-up passed on its one authorized Free-plan call. It used 598 prompt and 187 completion tokens and produced a 207-byte diff touching one approved file. The fixture verified redaction, V0 integrity and Git apply check. Thirty focused local tests passed, including the missing-hunk regression, offset calculation and controlled timeout and rate-limit cases. [Delivery report](../report.md)
