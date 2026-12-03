# F07B-PILOT local model compatibility record

**Evidence date:** 2026-12-02 (archived run). **Review date:** 2026-12-03.
**Live pilot status:** NOT_RUN. The task owner directed this pass to use existing
evidence without running measurements. Acceptance remains pending.

## Model, runtime and provenance

| Item | Evidence |
|---|---|
| Base model | Qwen/Qwen3-Coder-30B-A3B-Instruct, revision `b2cff646eb4bb1d68355c01b18ae02e7cf42d120`, Apache-2.0. |
| GGUF | ggml-org/Qwen3-Coder-30B-A3B-Instruct-GGUF, revision `ef85c7f175f00be8af4e1de0c14e59ce7e5d0db3`, file `Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf`, Q4_K_M, 17,988,419,552 bytes. |
| GGUF SHA-256 | `f6050b4da22869aa3fb9d94bb3314e9fc5a027d4741c1f97761c387d6b2b2335`. The publisher's pinned response metadata matches the archive. Local binary hash validation remains NOT_RUN. |
| Runtime | The archive reports llama.cpp b12774 (1.1.0-dev, abbreviated commit `171527522`); the [published release](https://github.com/ggml-org/llama.cpp/releases/tag/b12774) resolves to `171527522610996f5f0acf12334e185156ca8f44`. Local runtime binary validation remains NOT_RUN. |
| Archived environment | Windows 11 Pro x64, Intel Core i9-14900K, AMD Radeon RX 9070 XT, 16 GiB dedicated VRAM, 32 GiB installed RAM. Vulkan was selected after testing HIP. Driver version and complete launch arguments are not available in the public archive excerpts. |

The [base-model revision](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct/tree/b2cff646eb4bb1d68355c01b18ae02e7cf42d120)
and [GGUF publisher record](https://huggingface.co/ggml-org/Qwen3-Coder-30B-A3B-Instruct-GGUF/blob/main/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf)
provide the upstream identities. The [resource-readiness record](LOCAL_AI_RESOURCE_READINESS_2026-12-02.md)
describes the archive checks. The [sanitized archive record](../../experiments/local-ai-readiness/2026-12-02.json)
contains the archive and source-member hashes, configurations and individual
benchmark samples.

## Archived loading and inference

The archive records start, stop and relocation. A one-slot loopback server then
returned HTTP 200 from the health, models and chat endpoints using its default
8,192-token profile. Its synthetic chat response contained `GENESIS-READY`.
The public excerpts give no model-load duration. Both configurations used f16
KV, all GPU layers with the stated CPU expert layers, flash attention enabled,
batch 1,024, microbatch 512, and no mmap.

| Context | CPU expert layers | Requests | Prompt tokens per request | Output tokens per request | Peak process dedicated VRAM (MiB) | Min. available system RAM (MiB) | Median first token (s) | Median total (s) | Finish reason |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 8,192 | 13 | 5 | 792–796 | 128 | 13,713.93 | 12,124 | 0.5499 | 3.5198 | `length` |
| 16,384 | 15 | 2 | 16,245 | 9 | 13,845.23 | 9,860 | 8.9114 | 9.1068 | `stop` |

The RAM column reports system availability. Model-load
duration, exact timeout thresholds, individual error outcomes and peak process
RAM are unavailable in the sanitized figures. The readiness record reports a
combined 4/4 error and timeout check result, without the individual thresholds or
timings needed to reproduce or characterize a timeout. The near-limit 16K case
produced a short marker. The archived runs support only the listed workload and
offload configurations on that specific system. They supply no general 16 GiB
fit, sustained-load, long structured-response or CUDA compatibility result.

## Decision and follow-up

Keep Qwen3-Coder 30B-A3B as specified in [ADR 0007](0007-local-llm-and-approval-authority.md).
Treat the profiles as reference configurations and keep live target compatibility
unverified. CUDA is not available on Apple M3. The archived Windows/Vulkan
observations apply only to the recorded device.
No purchase or paid provider request was made.

The [F07B-PILOT technical report](../F07B-PILOT.md) records the outstanding
FR-054, NFR-13 and NFR-16 evidence and the scope of this revision.
