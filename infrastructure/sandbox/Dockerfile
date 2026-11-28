FROM python:3.13.17-slim@sha256:d98cc29d3266e535dd9da1099688d9cb3ca4753813571e071763d17725460962

COPY runner.py /opt/genesis/runner.py
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/python", "-IB", "/opt/genesis/runner.py"]
