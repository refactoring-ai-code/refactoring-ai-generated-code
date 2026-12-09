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

FROM python:3.13.17-slim@sha256:d98cc29d3266e535dd9da1099688d9cb3ca4753813571e071763d17725460962

COPY --from=java /opt/java/openjdk /opt/java/openjdk
COPY --from=java /usr/share/maven /usr/share/maven
COPY --from=java /opt/genesis/maven /opt/genesis/maven
RUN ln -s /opt/java/openjdk/bin/java /usr/local/bin/java \
    && ln -s /usr/share/maven/bin/mvn /usr/local/bin/mvn \
    && java -version && mvn -v
COPY python-requirements.txt /tmp/python-requirements.txt
RUN /usr/local/bin/python -m pip install --disable-pip-version-check --no-cache-dir \
        --only-binary=:all: --require-hashes -r /tmp/python-requirements.txt \
    && mkdir -p /opt/genesis \
    && printf '[pytest]\n' > /opt/genesis/pytest.ini
COPY runner.py /opt/genesis/runner.py
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/python", "-IB", "/opt/genesis/runner.py"]
