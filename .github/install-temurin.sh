#!/usr/bin/env bash
# Ubuntu x64 runners use the exact Temurin release without API version resolution.
set -euo pipefail
test "$(uname -sm)" = "Linux x86_64"
work=$(mktemp -d "${RUNNER_TEMP:?}/temurin.XXXXXXXX")
archive="$work/jdk.tar.gz"
digest=51fb4d03a4429c39d397d3a03a779077159317616550e4e71624c9843083e7b9
curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --retry 2 --max-time 180 --max-filesize 207789015 --output "$archive" \
    'https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.4%2B7/OpenJDK21U-jdk_x64_linux_hotspot_21.0.4_7.tar.gz'
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --strict
tar -xzf "$archive" -C "$work"
jdk="$work/jdk-21.0.4+7"
"$jdk/bin/java" -version
printf 'JAVA_HOME=%s\nJAVA_HOME_21_X64=%s\n' "$jdk" "$jdk" >> "$GITHUB_ENV"
printf '%s/bin\n' "$jdk" >> "$GITHUB_PATH"
