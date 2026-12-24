"""Run deterministic scanners on Linux and a pinned loopback review on the model host."""

import argparse
import asyncio
import json
import os
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import rfc8785

from backend.analyzers.local_llm import LocalReview, Runtime
from backend.analyzers.local_llm.context import Context
from backend.analyzers.local_llm.service import request_for
from backend.analyzers.security.pipeline import MASK, Scan, normalize
from backend.core.schemas.validation import validate_bundle
from backend.language_adapters.analysis import analyze_snapshot
from backend.validation.candidates.analysis import _scan

PATH = "score.py"
SOURCES = {
    PATH: b"def normalize(value):\n    # private-fixture-marker\n    return max(value, 0)\n",
    "requirements.txt": b"pytest==9.2.0\n",
}


def prepare(path):
    manifest = {"schema_version": "1.0", "files": [
        {"path": name, "sha256": sha256(raw).hexdigest(), "size": len(raw),
         "detected_language": "python" if name == PATH else "unknown"}
        for name, raw in sorted(SOURCES.items())
    ], "excluded": []}
    digest = sha256(rfc8785.dumps(manifest)).hexdigest()
    results = _scan(SOURCES, Path(os.environ["GENESIS_OSV_CACHE"]))
    if len(results) != 3 or any(r.status != "COMPLETED" for r in results):
        raise RuntimeError([(r.tool, r.status) for r in results])
    scan = normalize({
        "project_id": "project:f15-review", "version_id": "version:f15-review",
        "manifest": manifest, "manifest_sha256": digest,
    }, SOURCES, results)
    with TemporaryDirectory() as work:
        for name, raw in SOURCES.items():
            (Path(work) / name).write_bytes(raw)
        symbols = analyze_snapshot(Path(work), manifest, digest, scan.bundle.scope).bundle
    path.write_bytes(rfc8785.dumps({
        "scan": scan.bundle.model_dump(mode="json"), "public": scan.public,
        "symbols": symbols.model_dump(mode="json"),
    }))


async def review(path, port, limit):
    packet = json.loads(path.read_bytes())
    scan = Scan(validate_bundle(packet["scan"]), packet["public"])
    symbols = validate_bundle(packet["symbols"])
    ids = tuple(r.id for r in symbols.records if r.kind == "Symbol" and r.name == "normalize")
    paths, masks = frozenset({PATH}), {PATH: frozenset({2})}
    context = Context(scan, symbols, SOURCES, paths, masks)
    unit, = context.roots(ids)
    request = json.dumps(request_for(context, unit, max_findings=limit))
    if MASK not in request or "private-fixture-marker" in request:
        raise RuntimeError("Mask check failed")
    service = LocalReview(Runtime(f"http://127.0.0.1:{port}/v1", timeout=180), max_findings=limit)
    result = await service.review_sources(
        scan, symbols, SOURCES, symbol_ids=ids, authorized_paths=paths, additional_masks=masks,
    )
    print(json.dumps({
        "source_sha256": scan.bundle.scope.baseline_sha256,
        "scanners": scan.public["scanners"], "mask_verified": True,
        "profile": asdict(result.profile) if result.profile else None,
        "units": [asdict(item) for item in result.units],
        "status": result.status, "reason": result.reason,
        "categories": [item["category"] for item in result.evidence_receipts],
    }, indent=2))
    if result.status != "COMPLETED" or not result.units:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "review"])
    parser.add_argument("packet", type=Path)
    parser.add_argument("--standalone", action="store_true")
    parser.add_argument("--limit", choices=(1, 3), type=int, default=3)
    parser.add_argument("--port", type=int, default=18085)
    args = parser.parse_args()
    if args.standalone:
        SOURCES[PATH] = SOURCES[PATH].replace(b"max(value, 0)", b"value if value >= 0 else 0")
    if args.operation == "prepare":
        prepare(args.packet)
    else:
        asyncio.run(review(args.packet, args.port, args.limit))
