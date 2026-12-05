# F07B-LOCAL #20 delivery report

Burkay Çakar (@cakarburkayy), rotation index 0. Branch `feature/20-f07b-local`
starts at canonical `main` `4ab111a04742079c029353c3531b573a90c01478`, repository
1391020028. The working tree was clean at startup. The GitHub assignment,
[task #20](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/20),
its native parent #4 and hard prerequisites #18 and #19 agree with the registry.

[F07A-SCAN #18](docs/F07A-SCAN.md) was accepted in the record linked to
[PR #84](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/84).
[F07B-PILOT #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/94)
published task head `bf61997924c0033c5467ab67e2fdc59740f95db4` and merged at
`0db12f6081c0e7ec007edd324290608038ea118b`. The
[pinned predecessor report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/0db12f6081c0e7ec007edd324290608038ea118b/report.md),
[technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/0db12f6081c0e7ec007edd324290608038ea118b/docs/F07B-PILOT.md),
PR CI and main CI were verified. Separate
[PR #95](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/95)
accepted the archived 8K and 16K results under an exception limited to #19.
The results document a marker and sampled memory on the RX 9070 XT. #20
requires its own live structured result on the approved RTX 4070 target.

## Implementation and acceptance evidence

The [technical report](docs/F07B-LOCAL.md) documents the new
`backend/analyzers/local_llm/` worker-side entry point and CIR validation,
`infrastructure/local_review_server.py` pinned one-slot launcher and
`metrics/f07b_local.py` evaluation. Source data enters only under explicit
path authorization and line masking. Local claims are manual review only and
the existing deterministic scanner result remains independently usable.

| Criterion | Result |
| --- | --- |
| Real file/line, evidence and valid response schema | PASS. The final [live RTX 4070 benchmark](metrics/f07b_local_live_2026-12-05.json) produced three validated unconfirmed findings from 10,700 input tokens and 564 output tokens in 259.95 s. The record retains the three failed attempts and the measured RAM and GPU memory peaks. |
| Model crash preserves deterministic results | PASS in focused tests using a real loopback connection that closes during inference. Offline, timeout, truncation and cancellation preserve the original scan as well. The post-shutdown live client returned `UNAVAILABLE` and preserved the original scan. |
| 30 benign labelled examples with independent Burkay and İsmail labels | All 30 real model runs were attempted. 27 passed response validation, two produced fabricated source references and one reported missing context. Burkay approved an author-assisted label list before receiving model predictions and later relayed İsmail Çevik’s independent labels in the task conversation. The two lists agree on all 30 cases. |
| Precision/recall and FP/FN denominators | Both lists give precision 13/22, completed-case recall 13/13, planned-positive recall 13/14, FP rate 9/14 and FN rate 0/13. The [case evaluation record](metrics/f07b_local_evaluation_2026-12-05.json) retains the labels, per-case outcomes and the incomplete positive and negative denominators. The sample provides no standalone security guarantee. |

## Local repository checks

The Windows model runner uses Python 3.13.17. Repository verification uses
Ubuntu WSL, the locked backend environment, Temurin 21.0.4+7, Maven 3.9.11
and Node 24.22.2. Scanner binaries and test advisory data were downloaded and
validated using the repository’s pinned scanner installer.

| Check | Result |
| --- | --- |
| `python -B -m unittest discover -s tests/governance -v` | PASS, 91 tests on Ubuntu WSL. |
| `uv run --project backend --locked ruff check backend/app backend/tests` | PASS on Ubuntu WSL. |
| `uv run --project backend --locked python -m pytest backend/tests` | PASS, 41 tests. An existing Starlette test-client deprecation warning was emitted. |
| Backend analyzer, adapter and evaluation Ruff checks | PASS on Ubuntu WSL. |
| F07A pinned scanner smoke tests | PASS, 4 real tool cases, 0 skipped. |
| Pinned Java helper and PMD/CPD setup | PASS. Maven built the helper and the PMD/CPD 7.29.0 archive hash verified. |
| `pytest -c backend/pyproject.toml --rootdir . tests/language_adapters -ra` | PASS on the initial implementation, 91 adapter tests and 0 skips, including 11 PMD/CPD cases. The updated focused F07B suite passed on Windows and Ubuntu WSL with 31 tests, including an owned V0 entry-point test. |
| Documentation, security, frozen-input and final staged diff checks | PASS. Documentation and security scripts returned exit 0. Raw protected bytes matched the baseline, and the pilot verified five V0 files and one frozen test. |

## Publication and handoff

The [task PR #96](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/96)
references #20 and requests İsmail’s independent review. The first PR head
passed the four task checks and the task dependency audit. Its
[Java pilot CI attempt](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47522224093/job/145680884951)
failed when Maven Central returned HTTP 429 for `maven-clean-plugin` 3.4.1.
Frozen input checks passed before and after the failed step. The failed pilot
job [passed on retry](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/47522224093/attempts/2). Current [PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/96/checks)
and main CI are verified during publication. Acceptance and issue updates
depend on the verified task merge and separate acceptance PR. The conditional next active
developer is Cafer Tayyar Kılınç (@caferkilinc) after verified separate acceptance.
