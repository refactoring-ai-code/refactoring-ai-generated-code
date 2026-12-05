# F07B-LOCAL — bounded local security review

[F07B-LOCAL #20](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/20)
implements the optional worker-side review described by FR-016, FR-017 and
FR-054 through FR-056. The module consumes the immutable V0 snapshot, a
deterministic F07A scan and a CIR symbol/dependency bundle for the same
project, version, analysis and run. Its trusted entry point is
`LocalReview.review_version`. The evaluator uses the source-bytes entry point
with generated, SHA-bound source and CIR coordinates. A caller supplies the
selected symbols, authorized relative paths and any additional lines to mask.
An unconfigured worker reports `DISABLED`.

## Evidence and dispatch

- The package reuses the CIR symbol index, dependency graph, scalar coordinates
  and source-hash checks. Authenticated V0 reads use F03's existing database
  ownership and manifest verifier. The Windows evaluation uses generated
  in-memory examples. The existing Java adapter emits declaration ranges.
  Python source with existing CIR symbols also supports splits at AST statement
  boundaries.
- Each request carries its own scope, numbered primary excerpt, related
  source-backed symbols, masked observations and unresolved dependency identifiers. Large
  declarations can split at contained symbol boundaries with the enclosing
  header and references. Any oversized fragment without a supported split
  receives `CONTEXT_LIMIT`. Cross-file evidence must appear inside the same
  request. Withheld or unresolved references make that review incomplete.
- The operator launches one pinned `llama.cpp` slot on loopback. The client
  verifies the alias, server build, template availability and per-slot context.
  It renders the chat template with `/apply-template`, counts the resulting
  prompt with `/tokenize` and reconciles it with completed generation usage.
  The exact input limit is 4,608 on the 8,192 profile. On the 16,384 profile
  the input target is 10,000 and the hard limit is 12,000. Both reserve 3,072
  output tokens and 512 safety tokens. The transport uses the pinned
  [llama.cpp server contract](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/server/README.md).
- One bounded FIFO serializes requests in the owning worker. Connection failure,
  crashed transport, timeout, cancellation, invalid JSON, output truncation or a
  budget failure leave the original deterministic `Scan` object intact. Only
  the readiness check has a retry. Inference is loopback-only.
- The schema binds unit and analysis IDs and allowed references per request.
  Validation also requires exact masked quotes, scoped file and symbol pairs
  and real line ranges. Scanner evidence must
  overlap an admitted citation. Stable receipt digests deduplicate findings.
  Validated local evidence is `UNCONFIRMED`, `SECURITY_REVIEW` and `INELIGIBLE`
  for quality refactoring. Receipts retain typed descriptions and source
  coordinates. They exclude prompt text, model prose, source quotes and
  operator paths.

## Reproduce

Use the checked model weights and runtime from the
[pilot compatibility record](DECISIONS/LOCAL_MODEL_PILOT_2026-12-03.md).
On the inference host, supply the local paths and a measured device profile.

```text
uv run --project backend --locked python infrastructure/local_review_server.py --server SERVER --weights GGUF --context 16384 --cpu-experts 42 --device Vulkan0
uv run --project backend --locked python -m metrics.f07b_local benchmark --output BENCHMARK.json
uv run --project backend --locked python -m metrics.f07b_local cases --output PREDICTIONS.json
uv run --project backend --locked python -m metrics.f07b_local score --predictions PREDICTIONS.json --burkay-labels BURKAY.json --ismail-labels ISMAIL.json --output SCORES.json
```

`--cpu-experts` and `--device` depend on the actual target. Only synthetic or
operator-authorized and reviewed masked material may enter the review. The
launcher verifies the model SHA-256 and runtime build identifier, binds to
`127.0.0.1` and disables context shifting and the web UI. Run the worker on
the inference host with the same loopback namespace.

## Evaluation

The [corpus](../metrics/f07b_local_cases.json) has 30 inert, synthetic Python
examples with explicit review policies. Label each example `true` when there
is a plausible security issue under its stated policy and `false` otherwise.
Each reviewer submits the corpus SHA-256, their GitHub username, an explicit
`model_outputs_seen: false` and a `labels` map covering L01 through L30. Label
the cases separately before looking at the other review or model predictions.
This evaluation measures case-level classification with one finding allowed per
example. It reports each reviewer separately, records disagreement IDs, and
keeps failed runs separate from true
negatives. Precision uses TP/(TP+FP) and completed-case recall uses TP/(TP+FN).
Completed-case FP and FN rates use all completed negative and positive examples
respectively. Planned-positive recall includes failed and missing positives in
the denominator. Ratios with zero denominator are undefined. Results from the
sample provide no standalone security guarantee.

The approved target is a Windows RTX 4070 Laptop GPU with 8,188 MiB device
memory as reported by NVIDIA-SMI. The verified loopback profile uses Windows
Vulkan0, llama.cpp b12774 (`171527522`), the pinned Q4_K_M GGUF, 16,384 context,
one slot, all GPU-capable layers and 42 CPU expert layers. The launcher verified
the installed model SHA-256 before it started. The initial 10,577-token request
timed out at 300 seconds. The second attempt returned 565 output tokens and
failed the scope check. The third returned 597 output tokens and cited scanner
evidence that was absent from the request. The earlier narrow schema passed a
small diagnostic. The final schema constrains scanner evidence to the supplied
identifiers as well. A new live run is in progress.
Burkay reviewed all 30 cases and approved an
author-assisted label list before viewing model predictions. İsmail’s blind
labels and final precision/recall are pending.

See the [delivery report](../report.md) for repository and publication checks.
