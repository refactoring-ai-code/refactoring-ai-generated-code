"""Launch the pinned local review model on a single loopback slot."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
from pathlib import Path

WEIGHTS_SHA256 = "f6050b4da22869aa3fb9d94bb3314e9fc5a027d4741c1f97761c387d6b2b2335"
WEIGHTS_SIZE = 17_988_419_552
MODEL = "Qwen3-Coder-30B-A3B-Instruct"


def server_command(binary: Path, weights: Path, *, context: int, cpu_experts: int,
                   device: str, port: int) -> tuple[list[str], dict[str, str]]:
    if not 1 <= port <= 65535 or context not in (8192, 16384) or not 0 <= cpu_experts <= 48:
        raise ValueError("Invalid local model profile.")
    if not re.fullmatch(r"(?:Vulkan|CUDA)\d+", device):
        raise ValueError("Select an explicit Vulkan or CUDA device.")
    # Prevent operator-wide llama.cpp defaults from changing network or model settings.
    env = {key: value for key, value in os.environ.items() if not key.startswith("LLAMA_ARG_")}
    version = subprocess.run([str(binary.resolve()), "--version"], capture_output=True,
                             text=True, timeout=20, check=True, env=env)
    if not re.search(r"build 12774, commit 171527522\b", version.stdout + version.stderr):
        raise ValueError("llama.cpp build b12774 is required.")
    with weights.open("rb") as source:
        size = os.fstat(source.fileno()).st_size
        if (size != WEIGHTS_SIZE
                or hashlib.file_digest(source, "sha256").hexdigest() != WEIGHTS_SHA256):
            raise ValueError("The local GGUF does not match the pinned artifact.")
    return [
        str(binary.resolve()), "--model", str(weights.resolve()), "--alias", MODEL,
        "--host", "127.0.0.1", "--port", str(port), "--parallel", "1", "--ctx-size", str(context),
        "--device", device, "--n-gpu-layers", "all", "--n-cpu-moe", str(cpu_experts),
        "--flash-attn", "on", "--batch-size", "512", "--ubatch-size", "256",
        "--cache-type-k", "f16", "--cache-type-v", "f16", "--jinja", "--no-context-shift",
        "--no-webui", "--log-disable",
    ], env


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--context", type=int, choices=(8192, 16384), default=8192)
    parser.add_argument("--cpu-experts", required=True, type=int)
    parser.add_argument("--device", required=True)
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    command, env = server_command(args.server, args.weights, context=args.context,
                                  cpu_experts=args.cpu_experts, device=args.device, port=args.port)
    raise SystemExit(subprocess.run(command, env=env).returncode)


if __name__ == "__main__":
    main()
