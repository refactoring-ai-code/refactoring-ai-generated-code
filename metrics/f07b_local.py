"""Run live synthetic trials and score independent F07B-LOCAL labels."""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import rfc8785

from backend.analyzers.local_llm import LocalReview, Runtime
from backend.analyzers.local_llm.context import Context
from backend.analyzers.local_llm.service import request_for
from backend.analyzers.security.pipeline import normalize
from backend.analyzers.security.scanners import Receipt
from backend.analyzers.security.snapshot import identifier, timestamp
from backend.core.schemas.validation import validate_bundle

CASES = Path(__file__).with_name("f07b_local_cases.json")
REVIEWERS = ("cakarburkayy", "ismail-cevik")


def fixture(case_id: str, path: str, text: str, language: str, first: int, last: int):
    raw = text.encode()
    sources = {path: raw}
    file_sha = sha256(raw).hexdigest()
    manifest = {"schema_version": "1.0", "files": [{"path": path, "size": len(raw),
                 "sha256": file_sha}], "excluded": []}
    digest = sha256(rfc8785.dumps(manifest)).hexdigest()
    scan = normalize({"project_id": "project:f07b-evaluation", "version_id": f"version:{case_id}",
                      "manifest_sha256": digest, "manifest": manifest}, sources, [
        Receipt("semgrep", None, None, (), 0, "UNAVAILABLE", "Synthetic model-only evaluation."),
    ])
    scope = scan.bundle.scope
    file = scan.bundle.files[0]
    base = {"schema_version": "1.0.0", "scope": scope, "subject_sha256": digest,
            "recorded_at": timestamp()}
    loc_id = identifier("location", digest, "declaration")
    symbol_id = identifier("symbol", digest, "declaration")
    symbols = validate_bundle({
        "schema_version": "1.0.0", "mode": "INTERCHANGE", "scope": scope,
        "files": [file], "artifacts": [], "attempts": [], "test_suites": [], "records": [
            {**base, "kind": "SourceLocation", "id": loc_id, "path": path, "file_id": file.id,
             "file_sha256": file_sha, "resolution": "RESOLVED", "reason": None,
             "start_line": first, "start_column": 1, "end_line": last,
             "end_column": len(text.split("\n")[last - 1]) + 1, "symbol_id": symbol_id},
            {**base, "kind": "Symbol", "id": symbol_id, "language": language, "name": "check",
             "signature": None, "location_id": loc_id, "resolution": "RESOLVED", "reason": None,
             "public_api": None, "evidence_ids": []},
        ],
    })
    return scan, symbols, sources, (symbol_id,), frozenset(sources)


def benchmark_source(groups: int) -> str:
    rules = [
        ("available", "!policy.enabled()", "continue;"),
        ("workspace", "!request.workspace().equals(policy.workspace())", "continue;"),
        ("review", "request.samples() > policy.maximum()", "continue;"),
        ("owner", "!request.actor().equals(policy.owner())", "continue;"),
        ("quota", "policy.maximum() < 1", "continue;"),
        ("scope", "!request.dryRun() && policy.previewOnly()", "continue;"),
        ("audit", "request.includeDetails() && policy.publicView()", "continue;"),
        ("policy", "request.samples() < 0", "continue;"),
    ]
    lines = ["final class SyntheticPolicy {",
             "static java.util.List<String> check(DemoRequest request, DemoPolicies policies) {",
             "    var queue = new java.util.ArrayList<String>();",
             "    if (!request.ownerApproved()) return java.util.List.of(\"preview available\");"]
    for index in range(groups):
        name, test, action = rules[index % len(rules)]
        if index == 27:
            name, test, action = (
                "audit", "policy.publicView()", "queue.add(policy.privateNote());",
            )
        # Different named cases retain inspectable static conditions throughout the unit.
        lines.extend((f'    for (var policy : policies.{name}Rules("sample-{index:03}")) {{',
                      f"        if ({test}) {{ {action} }}",
                      f'        queue.add(policy.publicName() + ":{name}-{index:03}");', "    }"))
    lines.extend(("    return java.util.List.copyOf(queue);", "}", "}", ""))
    return "\n".join(lines)


def benchmark_fixture(runtime: Runtime):
    low, high = 1, 260
    while low <= high:
        groups = (low + high) // 2
        source = benchmark_source(groups)
        case = fixture("structured", "SyntheticPolicy.java", source, "JAVA", 2, 5 + groups * 4)
        scan, symbols, sources, symbol_ids, paths = case
        context = Context(scan, symbols, sources, paths, {})
        count = runtime.measure(request_for(context, context.roots(symbol_ids)[0]))
        if 10400 <= count <= 10800:
            return case, count, groups
        if count < 10400:
            low = groups + 1
        else:
            high = groups - 1
    raise SystemExit("The exact tokenizer could not produce the representative benchmark input.")


async def run_case(service, case):
    scan, symbols, sources, ids, paths = case
    result = await service.review_sources(scan, symbols, sources, symbol_ids=ids,
                                          authorized_paths=paths)
    return {
        "status": result.status, "reason": result.reason,
        "profile": asdict(result.profile) if result.profile else None,
        "units": [asdict(unit) for unit in result.units],
        "findings": [
            {"category": receipt["category"], "locations": [
                {key: item[key] for key in ("path", "start_line", "end_line")}
                for item in receipt["locations"]
            ]} for receipt in result.evidence_receipts
        ],
    }


def ratio(numerator: int, denominator: int) -> dict:
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def read_labels(path: Path, reviewer: str, corpus_sha: str, ids: set[str]) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data["reviewer"] != reviewer or data["corpus_sha256"] != corpus_sha
            or data["model_outputs_seen"] is not False or set(data["labels"]) != ids
            or any(type(value) is not bool for value in data["labels"].values())):
        raise ValueError("Independent labels must cover the exact corpus before seeing output.")
    return data["labels"]


def scores(results: dict, labels: dict) -> dict:
    tp = fp = fn = tn = failed_pos = failed_neg = 0
    for case_id, expected in labels.items():
        row = results.get(case_id)
        if row is None or row["status"] != "COMPLETED":
            failed_pos += expected
            failed_neg += not expected
            continue
        predicted = bool(row["findings"])
        tp += predicted and expected
        fp += predicted and not expected
        fn += not predicted and expected
        tn += not predicted and not expected
    return {
        "planned": len(labels), "completed": tp + fp + fn + tn,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "failed_or_missing_positive": failed_pos, "failed_or_missing_negative": failed_neg,
        "precision_completed": ratio(tp, tp + fp), "recall_completed": ratio(tp, tp + fn),
        "false_positive_rate_completed": ratio(fp, fp + tn),
        "false_negative_rate_completed": ratio(fn, fn + tp),
        "recall_planned_positives": ratio(tp, tp + fn + failed_pos),
    }


async def run(args, cases, corpus_sha):
    runtime = Runtime(f"http://127.0.0.1:{args.port}/v1", timeout=args.timeout)
    max_findings = 3 if args.mode == "benchmark" else 1
    service = LocalReview(runtime, deadline=args.deadline, max_findings=max_findings)
    profile = runtime.profile()
    results = {"corpus_sha256": corpus_sha, "profile": asdict(profile),
               "max_findings": max_findings,
               "transport_timeout_seconds": args.timeout, "review_deadline_seconds": args.deadline}
    if args.mode == "benchmark":
        if profile.context != 16384:
            raise SystemExit("Structured benchmark requires the live 16K profile.")
        case, input_tokens, groups = benchmark_fixture(runtime)
        results["benchmark"] = {"groups": groups, "measured_input_tokens": input_tokens,
                                **await run_case(service, case)}
    else:
        results["cases"] = {}
        for row in cases:
            case = fixture(row["id"], "sample.py", row["source"], "PYTHON", 1,
                           len(row["source"].splitlines()))
            results["cases"][row["id"]] = await run_case(service, case)
            # Keep completed cases if the operator stops a long evaluation.
            write(args.output, results)
    write(args.output, results)


def write(path: Path, data: dict) -> None:
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("benchmark", "cases", "score"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--deadline", type=float, default=450)
    parser.add_argument("--case-id", action="append", help="Select a case for a diagnostic run.")
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--burkay-labels", type=Path)
    parser.add_argument("--ismail-labels", type=Path)
    args = parser.parse_args()
    corpus_sha = sha256(CASES.read_bytes()).hexdigest()
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    if args.case_id:
        ids = set(args.case_id)
        if args.mode != "cases" or not ids <= {case["id"] for case in cases}:
            parser.error("--case-id requires cases mode and existing example IDs")
        cases = [case for case in cases if case["id"] in ids]
    if args.mode != "score":
        asyncio.run(run(args, cases, corpus_sha))
        return
    if not all((args.predictions, args.burkay_labels, args.ismail_labels)):
        parser.error("score requires predictions and both independent label files")
    results = json.loads(args.predictions.read_text(encoding="utf-8"))
    if results["corpus_sha256"] != corpus_sha:
        raise SystemExit("The predictions are for a different corpus.")
    ids = {case["id"] for case in cases}
    burkay = read_labels(args.burkay_labels, REVIEWERS[0], corpus_sha, ids)
    ismail = read_labels(args.ismail_labels, REVIEWERS[1], corpus_sha, ids)
    write(args.output, {"corpus_sha256": corpus_sha, "label_disagreement_ids": sorted(
        case for case in ids if burkay[case] != ismail[case]), "scores": {
            REVIEWERS[0]: scores(results["cases"], burkay),
            REVIEWERS[1]: scores(results["cases"], ismail),
        }})


if __name__ == "__main__":
    main()
