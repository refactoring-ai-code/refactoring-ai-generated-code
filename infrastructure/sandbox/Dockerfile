FROM maven:3.9.11-eclipse-temurin-21@sha256:6fdc855a6ed81d288ca7ca37ac6ff5e9308b612485c0801d70b25a858c83d237 AS java
COPY pilot-cache.xml /tmp/pilot-cache.xml
RUN set -eu; \
    mvn -B -ntp -Dmaven.repo.local=/opt/genesis/maven -f /tmp/pilot-cache.xml \
      org.apache.maven.plugins:maven-dependency-plugin:3.9.0:go-offline; \
    for version in 1.12.1 1.12.2; do \
      mvn -B -ntp -Dmaven.repo.local=/opt/genesis/maven -f /tmp/pilot-cache.xml \
        org.apache.maven.plugins:maven-dependency-plugin:3.9.0:get \
        "-Dartifact=org.junit.platform:junit-platform-launcher:$version"; \
    done; \
    chmod -R a+rX /opt/genesis/maven

FROM python:3.13.17-slim@sha256:d98cc29d3266e535dd9da1099688d9cb3ca4753813571e071763d17725460962 AS java-python

COPY --from=java /opt/java/openjdk /opt/java/openjdk
COPY --from=java /usr/share/maven /usr/share/maven
COPY --from=java /opt/genesis/maven /opt/genesis/maven
RUN ln -s /opt/java/openjdk/bin/java /usr/local/bin/java \
    && ln -s /usr/share/maven/bin/mvn /usr/local/bin/mvn \
    && java -version && mvn -v
RUN printf '%s\n' \
        'coverage==7.18.0 --hash=sha256:b4f867fe47373534b6caed43cbe3882a0f14766aa272e448a1cfc78595538185' \
        'iniconfig==2.3.1 --hash=sha256:9121e2c1fdb355232495be3194c8dfe87ccc2d5dee45947b78e68f499790d7a7' \
        'packaging==26.3 --hash=sha256:d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c' \
        'pluggy==1.7.0 --hash=sha256:7dd7b0d8832ba3cb632c306926ded123429211b83641b35dc5c41ad2d34f9bec' \
        'pygments==2.21.0 --hash=sha256:2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9' \
        'pytest==9.2.0 --hash=sha256:07acdcf88ec174f907dc01af70bf52d49b014bbab03faeeade31c96b18c2e588' \
    | /usr/local/bin/python -m pip install --disable-pip-version-check --no-cache-dir \
        --only-binary=:all: --require-hashes -r /dev/stdin \
    && mkdir -p /opt/genesis \
    && printf '[pytest]\n' > /opt/genesis/pytest.ini
COPY runner.py /opt/genesis/runner.py
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/python", "-IB", "/opt/genesis/runner.py"]

FROM node:24.22.2-bookworm-slim@sha256:01d566e8d94d8c619591d78652babfccd3c6992a3dffa9ed5ab39e11cf6c70e9 AS jsts-tools
WORKDIR /opt/genesis/jsts
COPY --from=jsts-toolchain package.json package-lock.json sandbox.mjs ./
RUN npm ci --ignore-scripts --no-audit --no-fund \
    && mkdir -p /opt/genesis/node-libs \
    && ldconfig -p | awk '/libstdc\+\+\.so\.6 / {print $NF; exit}' | xargs -r -I '{}' \
        cp -L '{}' /opt/genesis/node-libs/libstdc++.so.6 \
    && test -f /opt/genesis/node-libs/libstdc++.so.6

FROM java-python AS jsts
USER root
COPY --from=jsts-tools /usr/local/bin/node /usr/local/bin/node
COPY --from=jsts-tools /opt/genesis/jsts /opt/genesis/jsts
COPY --from=jsts-tools /opt/genesis/node-libs /opt/genesis/node-libs
RUN printf '%s\n' '#!/bin/sh' \
    'exec env LD_LIBRARY_PATH=/opt/genesis/node-libs /usr/local/bin/node "$@"' \
    > /opt/genesis/jsts-node \
    && chmod 755 /opt/genesis/jsts-node \
    && /opt/genesis/jsts-node --version
USER 65532:65532

FROM jsts AS csharp
USER root
ADD --checksum=sha256:503f51433c556f1e9c7dacfd2f30d0c77fa4a4d0d9fb0d80859255a15f7fd56f https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-linux-x64.tar.gz /tmp/dotnet.tar.gz
RUN mkdir -p /opt/genesis/dotnet /opt/genesis/csharp /opt/genesis/nuget \
    && tar -xzf /tmp/dotnet.tar.gz -C /opt/genesis/dotnet \
    && rm /tmp/dotnet.tar.gz
COPY --from=csharp-toolchain Fixture.csproj packages.lock.json global.json NuGet.Config Offline.Config coverage.runsettings run.py /opt/genesis/csharp/
RUN cd /opt/genesis/csharp \
    && DOTNET_CLI_HOME=/tmp DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_NOLOGO=1 \
       DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1 \
       NUGET_PACKAGES=/opt/genesis/nuget \
       /opt/genesis/dotnet/dotnet restore Fixture.csproj --locked-mode --configfile NuGet.Config \
       -p:NuGetAudit=true -p:WarningsAsErrors=NU1901%3BNU1902%3BNU1903%3BNU1904 \
    && chmod -R a+rX /opt/genesis/nuget
USER 65532:65532

# Retain the existing default build without a named JS/TS context.

FROM csharp AS go
USER root
RUN mkdir -p /opt/genesis/gosdk /opt/genesis/go-modcache \
    && python -c 'import urllib.request; urllib.request.urlretrieve("https://go.dev/dl/go1.26.12.linux-amd64.tar.gz", "/tmp/genesis-go.tar.gz")' \
    && echo '625e6b3f7170876645a980a9c5813c1bba8b3182ba2d06f002b8dcbb599b9f1f  /tmp/genesis-go.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/genesis-go.tar.gz --strip-components=1 -C /opt/genesis/gosdk \
    && rm /tmp/genesis-go.tar.gz
COPY --from=go-toolchain go.mod go.sum run.py /opt/genesis/go-profile/
RUN cd /opt/genesis/go-profile \
    && GOMODCACHE=/opt/genesis/go-modcache GOENV=off GOWORK=off GOTOOLCHAIN=local GOVCS='*:off' \
        /opt/genesis/gosdk/bin/go mod download \
    && GOMODCACHE=/opt/genesis/go-modcache GOENV=off GOWORK=off GOTOOLCHAIN=local GOPROXY=off \
        /opt/genesis/gosdk/bin/go mod verify \
    && chmod -R a-w /opt/genesis/go-modcache
# Compile the trusted seed without executing any test or user source.
RUN cd /opt/genesis/go-profile \
    && printf '%s\n' 'package seed' 'func flag(v bool) bool { return !v }' > seed.go \
    && printf '%s\n' 'package seed' 'import ("testing"; "github.com/google/uuid")' \
        'func TestSeed(t *testing.T) { _ = uuid.Nil; _ = flag(false) }' > seed_test.go \
    && GOCACHE=/opt/genesis/go-build-cache GOMODCACHE=/opt/genesis/go-modcache \
        GOENV=off GOWORK=off GOTOOLCHAIN=local GOPROXY=off CGO_ENABLED=0 GOMAXPROCS=2 \
        /opt/genesis/gosdk/bin/go test -c -p=2 -mod=readonly -vet=off -covermode=count \
        -o /tmp/genesis-go-seed.test . \
    && rm seed.go seed_test.go /tmp/genesis-go-seed.test \
    && chmod -R a-w /opt/genesis/go-build-cache
USER 65532:65532

FROM go AS cpp
USER root
ADD --checksum=sha256:88ebb839a7a54c97dceb647e2a2bfa2451d6f440801ceef3d56f654022637eb9 https://deb.debian.org/debian/pool/main/z/zlib/zlib1g-dev_1.3.dfsg+really1.3.1-1+deb13u1_amd64.deb /tmp/genesis-cpp-debs/zlib1g-dev_1.3.dfsg+really1.3.1-1+deb13u1_amd64.deb
ADD --checksum=sha256:8c27c342230503b73dfde629642c3b352e87b554e06d60cf58772f236a305ceb https://deb.debian.org/debian/pool/main/z/zlib/zlib1g_1.3.dfsg+really1.3.1-1+deb13u1_amd64.deb /tmp/genesis-cpp-debs/zlib1g_1.3.dfsg+really1.3.1-1+deb13u1_amd64.deb
COPY --from=cpp-toolchain debian-amd64.sha256 /opt/genesis/cpp/debian-amd64.sha256
RUN set -eu; \
    test "$(dpkg --print-architecture)" = amd64; \
    apt-get update; \
    mkdir -p /tmp/genesis-cpp-debs; \
    cd /tmp/genesis-cpp-debs; \
    apt-get download 'clang-19=1:19.1.7-3+b1' 'clang-tidy-19=1:19.1.7-3+b1' \
      'llvm-19=1:19.1.7-3+b1' 'libclang-rt-19-dev=1:19.1.7-3+b1' \
      'cmake=3.31.6-2' 'cmake-data=3.31.6-2' 'ninja-build=1.12.1-1'; \
    for apt_file in *%3a*.deb; do [ ! -e "$apt_file" ] || mv "$apt_file" "$(printf '%s' "$apt_file" | sed 's/_[0-9][0-9]*%3[aA]/_/')"; done; \
    sha256sum -c /opt/genesis/cpp/debian-amd64.sha256; \
    apt-get install -y --no-install-recommends ./*.deb; \
    clang++-19 --version; clang-tidy-19 --version; cmake --version; ctest --version; \
    llvm-cov-19 --version; llvm-profdata-19 --version; \
    rm -rf /var/lib/apt/lists/* /tmp/genesis-cpp-debs
COPY --from=cpp-toolchain compilation.py run.py CMakeLists.txt cpp-dependencies.spdx.json /opt/genesis/cpp/
USER 65532:65532

FROM java-python AS default
