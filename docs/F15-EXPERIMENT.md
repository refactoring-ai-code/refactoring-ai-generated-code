# F15-EXPERIMENT — matched local evaluation

## Study population

The [screened ledger](../metrics/f15-protocol.json) records the full local
candidate pool. Qwen3-Coder-30B-A3B-Instruct on an RX 9070 XT generated
18 independent Python list-processing functions, one attempt each.
No quality defect was requested. Each source and nine inputs with expected
outputs were retained privately as UTF-8, alongside the prompt, completion,
timestamps, usage and raw scan. Artifact hashes bind each input and test.
The study pin is 0e0039454798c75dc08fdd2b7b7857ce4b0d04ea0a0d800dec3db970cd147314.
The public files contain task descriptions and oracles. They do not contain
the model-generated function bodies. Reproduction requires access to the
operator's private originals. Regeneration creates a new revision.

Admission required successful compilation, an isolated test pass, and one
or more selected Ruff diagnostics. All 18 passed, with 162 baseline cases.
All functions lacked a public docstring (D103). One used a map with lambda
(C417), another a list-building loop (PERF401). These findings measure
documentation and two localized simplifications. They cannot establish a
general reduction in technical debt. The Java pilot is separate and remains
unchanged. No P1 or cloud response contributes to this local experiment.

## Measurement

The [runner](../experiments/f15/study.py) hashes the protocol, itself, and
each source/test record and scan. The same nine cases check each candidate
in an isolated, network-disabled, non-root, read-only container with bounded
memory, process count and CPU. The complete function is the edit scope.
The signature and return list checks are specific to these functions.
The corrected coverage proxy counts visited executable statement lines using
Python line events. It is neither branch coverage nor a proof for untested inputs.
Branch counts are AST node counts. Clone coverage and billed cost are
unavailable. One file per isolated task means no cross-component merge.
Approval waiting is outside the measured workload. This research harness
does not exercise the product approval workflow.

Run from the repository root with the registered Docker image present
and the model listening only on loopback. The private directory must already
hold the matching source records and scans.

```sh
python -B -m unittest discover -s experiments/f15
python -B experiments/f15/observe.py run 0e0039454798c75dc08fdd2b7b7857ce4b0d04ea0a0d800dec3db970cd147314
python -B experiments/f15/analyze.py
```

The alternating schedule is SEQ1, PAR1, PAR2, SEQ2, SEQ3, PAR3. Two
pairs start sequentially. A single model slot serves one or two client
workers. Model prompt caching is disabled by request. OS, Docker and GPU
caches remain warm. Seed 36 and temperature zero do not guarantee identical
output. No candidate retry or transport retry is allowed. A rejected
candidate leaves V0 in place. The denominator includes failures.
The comparison reports wall time from workload submission through the
last validation. Queue, request and validation durations may overlap.
Only complete accepted workload pairs contribute to speedup.

## Measured results

[Freeze approval](../metrics/f15-freeze.json) preceded the first timed run.
All 108 scheduled executions started and completed. Each used one request,
with no failed calls, retries, cancellations, rejected candidates or units
left at V0. All passed the nine examples. The [summary](../results/f15/summary.json)
and [task timings](../results/f15/timings.json) are backed by six run ledgers.

| Pair | Sequential seconds | Two-worker seconds | Speedup |
|---|---:|---:|---:|
| 1 | 26.9547 | 22.3750 | 1.205× |
| 2 | 26.9728 | 21.4765 | 1.256× |
| 3 | 26.5537 | 21.3303 | 1.245× |

Mean speedup 1.235×, median 1.245×, range 1.205–1.256× across three valid
pairs. Median paired elapsed-time saving was 19.67%. Peak overlapping
task counts were one and two. Provider time includes waiting for the one
model slot. The experiment reports 8,430 input and 5,364 output tokens,
zero reported cached tokens and no cloud calls. Electricity cost is unknown.

The selected 20 Ruff observations fell to zero per run. Across repeated
measurements this is 120 to zero with 108/108 above the 50% threshold.
Only 18 distinct tasks were measured. Documentation accounted for 18 of
20 initial findings. A separate AST count rose from 19 to 20 branch-like
nodes per cohort. The result does not establish a complexity improvement
or behavior equivalence outside the examples. No whole-file condition ran.

### Coverage correction

The original trace module returned no visited lines for dynamically
compiled functions. Original covered fields in the protocol and six
ledgers are invalid and retained for audit only. The recorded zeroes could
not independently enforce the coverage guard. The [recheck](../experiments/f15/recheck.py)
uses line events from sys.settrace. It verified identical private byte hashes
and reran all 126 stored units in the same isolation, outside timed runs.
The [corrected ledger](../results/f15/coverage-recheck.json) shows 46/46
executable statement lines covered at V0 and 43/43 after each run.
All 1,134 recheck cases passed and no candidate decision changed.
This supplementary measurement did not generate new candidates or overwrite
the original records. The [record checks](../experiments/f15/test_records.py)
validate all joins, coverage, privacy fields, counts and concurrency.
