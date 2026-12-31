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
The coverage proxy counts visited executable statement lines using Python
trace. It is neither branch coverage nor a proof for untested inputs.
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
