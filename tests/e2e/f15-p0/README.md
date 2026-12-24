# F15-P0 local diagnostic · 2026-12-24

Release status is **BLOCKED**. This is an isolated model diagnostic on synthetic
inputs at revision `a259fbb5abab7a9bf18aaf23a69b5eab6e4418b3`. It does not run
the upload, Gate 1, cloud generation, candidate verification, Gate 2 or final
archive paths. The evaluation fixture marks Semgrep unavailable. Neither scanner
coverage nor masking in the product is established here.

The repository launcher checked Qwen3-Coder-30B-A3B-Instruct Q4_K_M
(17,988,419,552 bytes, SHA-256
`f6050b4da22869aa3fb9d94bb3314e9fc5a027d4741c1f97761c387d6b2b2335`).
The Windows host used an RTX 4070 Laptop GPU, Vulkan0, 42 CPU expert layers,
one slot and 16,384 context tokens. The runtime returned build
`b12774-171527522`. Reproduce with the pinned local server and weight paths.

```text
uv run --project backend --locked python infrastructure/local_review_server.py --server SERVER --weights GGUF --context 16384 --cpu-experts 42 --device Vulkan0 --port 18085
uv run --project backend --locked python -m metrics.f07b_local cases --case-id L01 --case-id L02 --port 18085 --output RESULT.json
```

The second command exited 0. The [sanitized results](qwen-diagnostic.json)
show two completed calls. L01 returned no findings in 21.03 s. L02 returned
SECRET_EXPOSURE at line 2 in 24.02 s. The latter label does not describe the
permissive role predicate on line 3. No accuracy or release claim follows from
these responses. This diagnostic is outside automatic pytest discovery.

## Source-bound scanner and Qwen trials

The local_review.py harness runs real Gitleaks, Semgrep and offline OSV on a
synthetic Python file and a pinned requirement. The Python adapter supplies
symbols. The second stage checks both inventories and the Git tree, selects
only score.py and verifies that the line-2 marker is absent from the masked
request. The two processes exchange the generated packet through a local
file. Run from the repository root with the root on PYTHONPATH. The Linux
stage requires the scanner tools and GENESIS_OSV_CACHE. The review host
requires the pinned loopback server shown above.

~~~text
python tests/e2e/f15-p0/local_review.py prepare PACKET
python tests/e2e/f15-p0/local_review.py review PACKET
python tests/e2e/f15-p0/local_review.py prepare SECOND_PACKET --standalone
python tests/e2e/f15-p0/local_review.py review SECOND_PACKET --standalone
python tests/e2e/f15-p0/local_review.py review SECOND_PACKET --standalone --limit 1
~~~

| Fixture and limit | Exit | Observation |
|---|---:|---|
| max call, 3 | 1 | [Missing dependency context](qwen-unresolved.json) |
| Inline expression, 3 | 1 | [Reference rejected](qwen-reference.json) |
| Inline expression, 1 | 0 | [Completed with CONFIGURATION](qwen-standalone.json) |

All three deterministic scanners completed and the masking assertion passed
for both inputs. The CONFIGURATION label on this simple arithmetic example
has no independent confirmation. These trials provide separate evidence of
local review and rejection handling. See the subsequent product trial below.


## Uploaded Python V0 at 7274d3e

[Sanitized receipts](qwen-upload.json) cover four real calls against the
same synthetic Python upload. Each run verified all three scanner results
and checked that the line 2 canary was masked before model transport.
The first call used review_version directly before worker extraction.
The worker then rejected two one-finding responses for fabricated
references. With the default three-finding limit it completed in 31.2 s.
The entire default test passed in 67.83 s including rejection of a wrong
path, both approvals, synthetic cloud replies, ZIP and report assertions.
Neither model label has independent confirmation. This sample establishes
integration and failure handling, with no claim of general model accuracy.

The test used WSL for Docker and scanners. A temporary stdio relay passed
only the six local runtime operations to the Windows Python Runtime on
loopback port 18085. No remote model was involved. With the pinned runtime
on the same host as the tests, use the F06 environment and run directly.

~~~sh
GENESIS_F15_LOCAL_PORT=18085 python -m pytest -c backend/pyproject.toml --rootdir . tests/validation/f15_live_local.py -s -q
~~~

Set GENESIS_F15_FINDINGS=1 to repeat the single-finding profile.
