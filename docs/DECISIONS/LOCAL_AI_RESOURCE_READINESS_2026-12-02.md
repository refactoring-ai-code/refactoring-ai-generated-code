# Local AI and cloud-provider resource readiness — 2026-12-02

**Status: resource obstacle resolved; NOT a task acceptance or product integration.** This maintenance records available equipment and access under [ADR 0007](0007-local-llm-and-approval-authority.md). No paid purchase or cloud call is authorized by this record. No rotation, task assignment, accepted record, deadline, or dependency edge changes. F07B-PILOT #19 and F10-PATCH #25 become NOT STARTED; #25 still requires accepted #24 before selection/integration. #20 still requires accepted #19 and #18. Current active task remains #23.

## Local resource evidence

The developer supplied the updated installation report and measurement ZIP dated 2026-12-02. The archive passed CRC verification (151 entries), all 75 benchmark members are byte-identical to the preceding archive, and the supplied report matches its archived copy. Recorded local model SHA-256 matches the publisher digest in the installation evidence. The GGUF file and executable are not in the evidence ZIP, and no independent live Windows inference or direct publisher checksum retrieval was performed in this maintenance. The archived source hashes and selected raw numeric samples are in the [sanitized measurement record](../../experiments/local-ai-readiness/2026-12-02.json); original full archives remain with the developer. No private absolute workstation paths, raw source, keys, or executable/model binaries are published.

- Hardware: Windows 11 Pro x64, Intel i9-14900K, AMD RX 9070 XT 16 GiB dedicated VRAM, 32 GiB installed RAM.
- Model: Qwen/Qwen3-Coder-30B-A3B-Instruct, source revision b2cff646eb4bb1d68355c01b18ae02e7cf42d120; ggml-org GGUF revision ef85c7f175f00be8af4e1de0c14e59ce7e5d0db3; Q4_K_M, 17988419552 bytes; recorded digest f6050b4da22869aa3fb9d94bb3314e9fc5a027d4741c1f97761c387d6b2b2335.
- llama.cpp b12774 (reported 1.1.0-dev, commit 171527522), Vulkan selected over tested HIP. Loopback only, model alias Qwen3-Coder-30B-A3B-Instruct, one slot. Start/stop and post-relocation health, models and chat endpoint returned HTTP 200, chat marker GENESIS-READY.
- Default 8192 context, f16 KV, 13 CPU expert layers, GPU layers all, flash attention on, batch/microbatch 1024/512, no mmap. A separate 16384 profile with 15 CPU expert layers was validated; production integration must verify the active context rather than assume it.

| Measurement | Default 8K (5 requests) | Tested 16K f16 (2 near-limit marker requests) |
|---|---:|---:|
| Prompt tokens | 792–796 | 16245 each |
| Median input tok/s | 1620.89 | 1893.31 |
| Median output tok/s | 44.14 | 41.08 |
| Median first-token seconds | 0.5499 | 8.9114 |
| Median total seconds | 3.5198 | 9.1068 |
| Peak process dedicated GPU MiB | 13713.93 | 13845.23 |
| Minimum available system RAM MiB | 12124 | 9860 |

The default benchmark output was capped at 128 tokens (finish reason length); the 16K test returned only a nine-token marker. These measure throughput/context feasibility, not long JSON/security-review quality. The report records 9/9 synthetic Java/Python/JavaScript JSON tests, 4/4 error/timeout checks and successful relocation/start/stop. The 16K deployment profile still needs a representative structured-response test and sustained workload verification in the appropriate task. Do not infer security precision/recall from these samples. The full pilot acceptance and #20 real product integration/independent labelled evaluation remain outstanding.

## Cloud resource evidence

The developer ran an authenticated GET to the Groq OpenAI-compatible models endpoint and supplied successful model listing output containing openai/gpt-oss-120b, openai/gpt-oss-20b and other models. This verifies account/key access and model discovery, not successful generation or quota/cost policy. The free Groq fallback is authorized by ADR 0007; #25 must test actual masked generation, schema/scope enforcement, rate limits, timeout handling and an enforced no-unapproved-spend policy. Do not commit keys, print secrets, send real source in smoke tests, or bypass provider limits. The provider key remains operator-local.

## Implementation follow-up

[Local AST/SAST context packaging contract](../LOCAL_AI_CONTEXT_PACKAGING.md) specifies the bounded local review request construction and dispatch for #20, aligned with #23's existing dependency-aware context builder. It does not add a new native dependency or authorize parallel product implementation. Official pilot acceptance is still a distinct product task and handoff.
