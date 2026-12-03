# F07B-PILOT — Qwen3-Coder compatibility evidence

[F07B-PILOT #19](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/19)
records the model, runtime, hardware and inference evidence required by FR-054,
NFR-13 and NFR-16 in the [Turkish SRS](SRS.md). The
[compatibility record](DECISIONS/LOCAL_MODEL_PILOT_2026-12-03.md) gives the exact
revisions and per-profile VRAM and latency table. The
[architecture](ARCHITECTURE.md#local-review-input-and-dispatch-planned-20-2026-12-02)
and [ADR 0007](DECISIONS/0007-local-llm-and-approval-authority.md) place service
integration and the bounded, fallback-capable local review in #20.

## Evidence and acceptance status

| Criterion | Result | Evidence and limits |
| --- | --- | --- |
| Record exact model and runtime revisions | RECORDED | Publisher metadata verifies the Qwen source revision, pinned GGUF commit, file length and checksum, and the llama.cpp release commit. The sanitized archive records the configuration. Local model and runtime binaries were not revalidated. |
| Confirm the target GPU and access | ARCHIVED / LIVE NOT_RUN | The archived load, relocation and synthetic chat passed on Windows/Vulkan with the RX 9070 XT. The archive does not establish current access or the current driver. M3 has no CUDA. |
| Measure memory and timeout without a 16 GiB guarantee | ARCHIVED / LIVE NOT_RUN | Two archived profiles contain prompt and output token counts, finish reasons, peak dedicated VRAM, RAM availability and latency. Exact timeout details and peak process RAM are unavailable. |
| Prevent unapproved spending | PASS | This documentation-only pass used public metadata and repository evidence. It made no purchase or paid provider request. |

The publisher comparison was a metadata-only HTTPS HEAD request to the pinned
GGUF resolve URL. The response headers `X-Repo-Commit`, `X-Linked-Size` and
`X-Linked-ETag` matched the archived identity. The release API returned
llama.cpp b12774 and its full commit. This pass did not download the model or
runtime, load the model, send an inference request or run a benchmark. Existing
numeric results retain their archived provenance and are not current measurements.

The immediate next evidence gap is a live, revision-bound run on an authorized
target, including target driver, load result and duration, repeatable synthetic
requests, separate near-boundary and timeout outcomes, and memory and latency
samples with stated methods. This revision contains no new measurement because
the task owner directed the work to use existing evidence only. Pilot acceptance
remains pending. Service integration, representative structured output, AST/SAST request
packaging and independent security evaluation remain within #20.

See the [delivery report](../report.md) for local repository verification and
publication status. The original [readiness record](DECISIONS/LOCAL_AI_RESOURCE_READINESS_2026-12-02.md)
and [sanitized measurement archive](../experiments/local-ai-readiness/2026-12-02.json)
are the source for the historic observations.
