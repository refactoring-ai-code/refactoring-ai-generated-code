"""Monotonic instrumentation around the frozen study, with no prompt changes."""

import concurrent.futures
import threading
import time
from pathlib import Path

import study

tls = threading.local()
executor = concurrent.futures.ThreadPoolExecutor
run = study.runone


class ObservedPool(executor):
    def submit(self, fn, *args, **kwargs):
        queued = time.monotonic()

        def timed():
            tls.queued = queued
            return fn(*args, **kwargs)

        return super().submit(timed)


def observe(fn, label):
    def timed(*args, **kwargs):
        start = time.monotonic()
        try:
            response = fn(*args, **kwargs)
            if label == "provider":
                tls.metrics["cached"] = (
                    response["usage"]
                    .get("prompt_tokens_details", {})
                    .get("cached_tokens")
                )
            return response
        finally:
            tls.metrics[label] = round(time.monotonic() - start, 6)

    return timed


def task(item, label):
    start = time.monotonic()
    tls.metrics = dict(
        queued=tls.queued,
        start=start,
        queue=round(start - tls.queued, 6),
        provider=None,
        validation=None,
        cached=None,
    )
    row = run(item, label)
    tls.metrics["end"] = time.monotonic()
    study.save(
        Path("results/f15/timing") / label / (item["name"] + ".json"), tls.metrics
    )
    return row


if __name__ == "__main__":
    study.runone = task
    study.generate = observe(study.generate, "provider")
    study.check = observe(study.check, "validation")
    concurrent.futures.ThreadPoolExecutor = ObservedPool
    study.execute()
