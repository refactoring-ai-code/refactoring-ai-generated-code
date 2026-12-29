#!/bin/bash
# Run only with the pinned repository fixtures in an offline Linux container.
set -euo pipefail
test "$(id -u)" != 0
test ! -e /var/run/docker.sock
test "$(ls /sys/class/net)" = lo
test -n "${GENESIS_BOUNDARY_TMP:-}"
test "$PWD" = "$GENESIS_BOUNDARY_TMP"
export PATH="/opt/genesis/gosdk/bin:/opt/genesis/dotnet:$PATH"
export GO111MODULE=off GOPROXY=off DOTNET_CLI_TELEMETRY_OPTOUT=1
if [[ ${GENESIS_STAGED_FIXTURE:-0} != 1 ]]; then
fixtures=/work/tests/validation/fixtures
cp "$fixtures/f14-go/normalize.go" .
cp "$fixtures/f14-cs/Calculator.cs" .
cp "$fixtures/f14-cpp/src/"*.cpp "$fixtures/f14-cpp/include/normalize.hpp" .
cp /work/tests/e2e/fixtures/f14-mix/web-python/ui/Score.tsx .
cp /opt/mixed/Score.tsx Candidate.tsx
cp /work/tests/e2e/fixtures/f14-mix/web-python/service/score.py .
fi
sed -i 's/^package fixture$/package main/' normalize.go
clang++-19 -DGENESIS_OFFSET=2 -std=c++17 -c normalize.cpp scale.cpp bridge.cpp
ar rcs libboundary.a normalize.o scale.o bridge.o
go build -o boundary boundary.go normalize.go
./boundary
# Removing the C entry point must break the real link.
sed 's/genesis_enabled/genesis_missing/g' boundary.go > missing.go
if go build -o missing missing.go normalize.go 2>link.log; then exit 1; fi
grep -q genesis_missing link.log
echo 'PASS Go/C++ unresolved symbol rejected'
dotnet build Boundary.csproj -c Release --nologo
./boundary serve > port &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for i in {1..100}; do if test -s port; then break; fi; sleep .05; done
dotnet bin/Release/net10.0/Boundary.dll "$(cat port)"
python -B serve.py
