#!/usr/bin/env bash
# Host-side validation API. Docker guests retain their isolation.
set -euo pipefail
if [[ "$(uname -s)" != Linux ]]; then
  echo "The validation API requires an approved Linux Docker host." >&2
  exit 1
fi
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$root"
for setting in GENESIS_INPUT_POLICY GENESIS_INPUT_ACTOR_DIGESTS GENESIS_DATABASE_PATH \
               GENESIS_SANDBOX_IMAGE_ID GENESIS_OSV_CACHE; do
  if ! [[ -v "$setting" ]]; then
    printf 'Set the operator configuration %s\n' "$setting" >&2
    exit 1
  fi
done
if [[ ! "$GENESIS_SANDBOX_IMAGE_ID" =~ ^sha256:[a-f0-9]{64}$ ]]; then
  echo "Use an immutable SHA-256 sandbox image ID." >&2
  exit 1
fi
if [[ "$GENESIS_OSV_CACHE" != /* || ! -r "$GENESIS_OSV_CACHE/osv-scalibr/Maven/all.zip" ]]; then
  echo "The local Maven advisory archive is required." >&2
  exit 1
fi
for tool in uv git java gitleaks semgrep osv-scanner; do
  command -v "$tool" >/dev/null
done
docker_cli="$(PATH=/usr/local/bin:/usr/bin:/bin command -v docker)"
"$docker_cli" --host unix:///var/run/docker.sock image inspect "$GENESIS_SANDBOX_IMAGE_ID" >/dev/null
uv sync --project backend --locked
uv run --project backend --locked python -m backend.analyzers.quality.distribution
exec uv run --project backend --locked python -m uvicorn backend.app.main:app \
  --host 127.0.0.1 --port 8000
