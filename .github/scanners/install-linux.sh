#!/usr/bin/env bash
# Install the versions exercised by backend-checks on Ubuntu x86-64.
set -euo pipefail

if [[ "$(uname -s):$(uname -m)" != Linux:x86_64 ]]; then
  echo "The scanner downloads and Semgrep lock require Linux x86-64." >&2
  exit 1
fi

inputs="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
root="$(mktemp -d "${RUNNER_TEMP:?}/genesis-scanners.XXXXXXXX")"
bin="$root/bin"
advisory_dir="$root/smoke-osv-db/osv-scalibr/crates.io"
mkdir -p "$bin" "$advisory_dir"

download_verified() {
  local url="$1" digest="$2" destination="$3"
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --retry 2 --max-time 120 --output "$destination" "$url"
  printf '%s  %s\n' "$digest" "$destination" | sha256sum --check --strict
}

download_verified \
  'https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz' \
  '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb' "$root/gitleaks.tar.gz"
tar -xOzf "$root/gitleaks.tar.gz" gitleaks > "$bin/gitleaks"

download_verified \
  'https://github.com/google/osv-scanner/releases/download/v2.7.1/osv-scanner_linux_amd64' \
  'fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8' "$bin/osv-scanner"
chmod +x "$bin/gitleaks" "$bin/osv-scanner"

uv --no-config venv --no-python-downloads --python "$(command -v python)" "$root/semgrep"
uv --no-config pip sync --python "$root/semgrep/bin/python" --strict \
  --require-hashes --only-binary :all: "$inputs/semgrep-linux-x64.lock"
ln -s "$root/semgrep/bin/semgrep" "$bin/semgrep"

# A single pinned advisory exercises OSV's matching without exposing fixture
# dependency data or suggesting that this is a complete advisory database.
download_verified \
  'https://raw.githubusercontent.com/rustsec/advisory-db/a3cddcce0e06ffc1fa34edeb8fc16f1ff02533ec/crates/RUSTSEC-2020-0071.json' \
  'fb2d3ab41d56f0bd4ee649b4c92c1131d7c7752949672a61308c6d662411983c' "$root/advisory.json"
python - "$root/advisory.json" "$advisory_dir/all.zip" <<'PY'
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo

with ZipFile(sys.argv[2], "x") as archive:
    archive.writestr(ZipInfo("RUSTSEC-2020-0071.json"), Path(sys.argv[1]).read_bytes())
PY

if [[ -v GENESIS_INSTALL_MAVEN_ADVISORIES && "$GENESIS_INSTALL_MAVEN_ADVISORIES" == 1 ]]; then
  maven="$root/maven-osv-db/osv-scalibr/Maven"
  mkdir -p "$maven"
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --retry 2 --max-time 120 --max-filesize 536870912 --output "$maven/all.zip" \
    https://osv-vulnerabilities.storage.googleapis.com/Maven/all.zip
  sha256sum "$maven/all.zip"
  printf 'GENESIS_OSV_CACHE=%s\n' "$root/maven-osv-db" >> "$GITHUB_ENV"
fi

printf '%s\n' "$bin" >> "${GITHUB_PATH:?}"
printf 'GENESIS_SCANNER_SMOKE_DB=%s\n' "$root/smoke-osv-db" >> "${GITHUB_ENV:?}"
