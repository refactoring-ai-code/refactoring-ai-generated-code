# F15 mixed boundary checks

These opt-in checks copy fixed repository examples into an empty Linux
temporary directory. Never run them on uploaded projects. The controller
must have no Docker socket, no external network and a non-root UID.

The tests expect the F06 cpp image with Clang 19, its Go SDK and .NET SDK,
plus libicu76 on Debian 13. Copy the pinned frontend dependencies installed
with npm ci --ignore-scripts under Node 24.22.2 to /opt/node_modules and
the repository tests to /work/tests. The ECMAScript toolchain must include
TypeScript at /opt/genesis/jsts/node_modules/typescript. Run the following
in the isolated controller after mounting this directory at /opt/edge and
[the React candidate](../../../../frontend/tests/mixed/Score.tsx) directory
read-only at /opt/mixed. Use the same frontend lockfile as the jsdom tests.

```sh
export GENESIS_BOUNDARY_TMP="$(mktemp -d)"
export HOME="$GENESIS_BOUNDARY_TMP/home" DOTNET_CLI_HOME="$GENESIS_BOUNDARY_TMP/home"
export GOCACHE="$GENESIS_BOUNDARY_TMP/gocache" CC=clang-19 CXX=clang++-19 CGO_ENABLED=1
mkdir "$HOME"
cp -r /opt/edge/. "$GENESIS_BOUNDARY_TMP/"
cd "$GENESIS_BOUNDARY_TMP"
ln -s /opt/node_modules node_modules
bash check.sh
```

- Go calls the C++ implementation through a C wrapper. A second link with
  an absent symbol must fail for that specific symbol.
- A .NET client compares Go HTTP responses with the fixture's Clamp method,
  checks missing input and rejects a string where an integer is required.
- React renders the Python score in jsdom. The unchanged fixture also renders
  an invalid string as a negative control. The candidate must settle and
  display Unavailable for the same response. Both must display zero for
  the valid response. The frontend suite also checks aborted requests,
  malformed bodies, HTTP errors, content type and safe integer bounds.
  The adapter servers and ABI bridge belong to the test harness.

These observations do not change the fixture links from UNRESOLVED or
authorize a production release.
