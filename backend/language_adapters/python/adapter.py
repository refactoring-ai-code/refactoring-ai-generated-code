"""Python component analysis on the same verified snapshot and CIR as Java."""

import ast
import platform
from importlib.metadata import PackageNotFoundError, version

from backend.language_adapters.capabilities import CapabilityState, capability_records, ratio
from backend.language_adapters.router import Component

from .quality import measure_quality
from .records import Records, proof, provenance


def _parse(raw: bytes) -> dict:
    try:
        tree = ast.parse(raw, filename="<snapshot>", mode="exec")
    except SyntaxError as error:
        return {"status": "SYNTAX_ERROR", "reason": "invalid Python syntax", "line": error.lineno}
    except (RecursionError, ValueError):
        return {"status": "UNAVAILABLE", "reason": "AST parse did not complete"}
    return {"status": "PARSED", "reason": None, "ast_nodes": sum(1 for _ in ast.walk(tree))}


def analyze_component(
    component: Component, *, base: dict, identify: callable, files: dict, sources: dict,
) -> tuple[list[dict], list[dict], dict, list[dict]]:
    recorder = Records(base, identify, component.component_id, files, sources)
    python_version = platform.python_version()
    parser = provenance("python-ast", python_version, {"mode": "exec", "adapter_version": 1})
    file_reports = [{"path": path, **_parse(sources[path])} for path in component.paths]
    parse_id = recorder.evidence("parse", parser, file_reports)
    parsed = sum(item["status"] == "PARSED" for item in file_reports)
    confidence, reason = ratio(parsed, len(file_reports), "Python files")
    states = {
        "parse": CapabilityState("SUPPORTED", confidence=confidence, confidence_reason=reason),
        "build": CapabilityState("NOT_IMPLEMENTED", "no Python build capability was measured"),
        "test": CapabilityState("UNAVAILABLE", "pytest was not executed by this static analysis"),
        "coverage": CapabilityState("UNAVAILABLE", "no sandbox coverage.py evidence was collected"),
        "security": CapabilityState("NOT_IMPLEMENTED", "no Python security scan was run"),
        "safe_patch": CapabilityState("NOT_IMPLEMENTED", "Python patch validation is unavailable"),
    }
    proofs = {"parse": proof(parser, parse_id, ("python", python_version))}
    try:
        from .symbols import SymbolRun, collect_symbols

        libcst_version = version("libcst")
    except (ImportError, PackageNotFoundError):
        unavailable = CapabilityState("UNAVAILABLE", "LibCST runtime or version is unavailable")
        states.update(symbol=unavailable, dependency=unavailable)
    else:
        observation = SymbolRun()
        for report in file_reports:
            if report["status"] == "PARSED":
                report["libcst"] = collect_symbols(recorder, report["path"], observation)
        complete = any(item.get("libcst", {}).get("status") == "COMPLETED" for item in file_reports)
        if complete:
            tool = provenance("libcst", libcst_version, {
                "providers": ["PositionProvider", "ScopeProvider"], "adapter_version": 1,
            })
            evidence_id = recorder.evidence(
                "symbols", tool, {"files": file_reports, "observations": recorder.entries[1:]},
                locations=observation.locations, symbols=observation.symbols,
            )
            symbol_confidence, symbol_reason = ratio(
                observation.resolved_symbols, len(observation.symbols), "Python symbols",
            )
            edge_confidence, edge_reason = ratio(
                observation.resolved_references, observation.references, "Python call sites",
            )
            states["symbol"] = CapabilityState(
                "SUPPORTED", confidence=symbol_confidence, confidence_reason=symbol_reason,
                limitations=("class and function definitions and module call owners",),
            )
            states["dependency"] = CapabilityState(
                "SUPPORTED", confidence=edge_confidence, confidence_reason=edge_reason,
                limitations=("local lexical calls; dynamic targets remain unresolved",),
            )
            proofs["symbol"] = proofs["dependency"] = proof(
                tool, evidence_id, ("python", python_version), ("libcst", libcst_version),
            )
        else:
            unavailable = CapabilityState("UNAVAILABLE", "no file completed LibCST scope analysis")
            states.update(symbol=unavailable, dependency=unavailable)

    states["quality"], quality_proof, quality = measure_quality(recorder, component.paths)
    if quality_proof:
        proofs["quality"] = quality_proof
    recorder.entries.extend(capability_records(
        record_base=base, identifier=identify, language="PYTHON",
        component_id=component.component_id, adapter_id=component.adapter_id,
        states=states, tool=None, toolchain=[], evidence_ids=[], proofs=proofs,
    ))
    details = component.as_dict()
    details.update(run_status="COMPLETED", parsed_files=parsed, parse_tool=parser, quality=quality)
    return recorder.entries, recorder.artifacts, details, file_reports
