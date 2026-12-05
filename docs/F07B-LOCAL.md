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

### Live 16K structured output

The approved Windows RTX 4070 Laptop GPU target ran the pinned Q4_K_M model
through llama.cpp b12774 (`171527522`) and Vulkan0, with 16,384 context tokens,
one slot, all GPU-capable layers and 42 CPU expert layers. The launcher verified
the 17,988,419,552-byte GGUF against the pinned SHA-256. The benchmark records
one completed and three unsuccessful attempts against the
[live evidence record](../metrics/f07b_local_live_2026-12-05.json).

| Live attempt | Exact input tokens | Output tokens | Elapsed | Source validation |
| --- | ---: | ---: | ---: | --- |
| Original schema | 10,577 | Unavailable | 300.06 s | Transport timeout |
| Numbered lines | 10,701 | 565 | 202.81 s | Scope mismatch rejected |
| Request-bound IDs | 10,701 | 597 | 218.44 s | Fabricated scanner evidence rejected |
| Request-bound scanner evidence | 10,700 | 564 | 259.95 s | Three source-aligned findings admitted as `UNCONFIRMED` |

The final run used a 600-second transport timeout and a 720-second overall
review deadline. Across 240 samples its cumulative process RAM high-water mark
was 20.832 GiB. The sampled process GPU peaks were 3.829 GiB dedicated and
3.940 GiB shared. Minimum sampled free physical RAM was 4.277 MiB on this host.
Elapsed time includes request packaging, tokenizer calls and generation.
The synthetic Java method benchmark and failed attempts describe only the
measured configuration and workload.

### Independent labels

The [model evaluation record](../metrics/f07b_local_evaluation_2026-12-05.json)
contains the 30-case denominator. All cases ran with the pinned local model.
27 completed, two returned fabricated source references and one reported missing
context. The three incomplete runs remain in the planned-case denominator.

Burkay reviewed all 30 cases and approved an author-assisted label list before
viewing model predictions. Burkay relayed İsmail Çevik’s independent positive
case list in the authorized task conversation. The lists agree on all 30 cases.

| Measure | Burkay Çakar | İsmail Çevik |
| --- | ---: | ---: |
| Completed-case confusion counts (TP / FP / FN / TN) | 13 / 9 / 0 / 5 | 13 / 9 / 0 / 5 |
| Precision among completed cases | 13/22 (59.1%) | 13/22 (59.1%) |
| Recall among completed positives | 13/13 (100%) | 13/13 (100%) |
| False-positive rate among completed negatives | 9/14 (64.3%) | 9/14 (64.3%) |
| False-negative rate among completed positives | 0/13 (0%) | 0/13 (0%) |
| Recall across all planned positives | 13/14 (92.9%) | 13/14 (92.9%) |

The incomplete set contains one positive and two negative cases under each
label list. The model supplies unconfirmed review suggestions, and the sample
provides no standalone security guarantee.

See the [delivery report](../report.md) for repository and publication checks.
