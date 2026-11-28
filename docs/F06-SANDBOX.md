# F06-SANDBOX isolated worker

[F06-SANDBOX #16](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/16) provides the isolated execution boundary for FR-018, FR-019, NFR-01 and NFR-17. The implementation entered `main` in [PR #74](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/74) at `a45e63824a94e0e6080fde2dd6df1b885d9a1810`.

| Component | Implementation |
|---|---|
| Worker | [backend/workers/sandbox.py](../backend/workers/sandbox.py) reads one trusted request and returns a structured execution receipt. |
| Input and evidence | [service.py](../backend/validation/sandbox/service.py) checks run ownership, dynamic execution consent, V0 and optional frozen-file digests. It binds metadata and existing CIR evidence to the source and run. Test requests require a sealed suite. |
| Docker control | [docker.py](../backend/validation/sandbox/docker.py) uses a local Linux daemon, cgroup v2 and an operator-approved image ID. It inspects the container configuration before starting it and removes the container after execution. |
| Image and runner | The [Dockerfile](../infrastructure/sandbox/Dockerfile) builds a pinned Python base. The [runner](../infrastructure/sandbox/runner.py) verifies the effective guest constraints before it decodes source bytes or starts a command. |

The configured profile uses UID and GID 65532, one CPU, 512 MiB of RAM with no additional swap, 64 processes, a 30-second soft CPU limit per process and a 45-second workload deadline. It disables networking, drops capabilities and uses a read-only root filesystem with bounded temporary mounts. Source bytes enter over stdin. The job container receives no host workspace, socket or secret mounts. Raw command output is discarded.

The worker reports separate reasons for time, CPU, memory, process, command and infrastructure outcomes. A zero exit code records command completion. The behavior outcome remains `UNVERIFIED` pending test discovery and normalization. Additional language toolchains and offline dependencies require an approved image.

## Operator entry point

Run from the repository root on a Linux worker with access to a local Docker Engine. Provide a trusted JSON request containing `actor_id`, `scope`, `operation` and `argv`. For a test request, include the sealed `frozen` suite and its exact manifest text. Set `GENESIS_DATABASE_PATH` to the configured workflow database. The consent version must match the recorded dynamic execution decision.

```sh
docker build -t genesis-sandbox:f06 infrastructure/sandbox
export GENESIS_SANDBOX_IMAGE_ID="$(docker image inspect --format '{{.Id}}' genesis-sandbox:f06)"
export GENESIS_SANDBOX_CONSENT_VERSION="<configured consent version>"
uv run --project backend --locked python -m backend.workers.sandbox < request.json
```

## Observed results

Seven implementation PR checks and six merge checks passed. On each revision, backend CI ran 39 backend tests and 38 language adapter tests. Application stack CI exercised the trusted development Compose stack. Controlled sandbox workloads, including infinite-loop, network and host-file denial, mount inspection and unsafe-environment scenarios, were `NOT_RUN`. The implementation PR contains no sandbox test files. See the [handoff report](../report.md) for the acceptance decision and CI links.
