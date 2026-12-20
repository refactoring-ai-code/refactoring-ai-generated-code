"""Authorize one run, send verified source bytes and return redacted CIR evidence."""

from __future__ import annotations

import base64
import json
import re
import stat
import struct
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Literal

import rfc8785
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.schemas.models import (
    Artifact,
    Capability,
    Confidence,
    ContractBundle,
    Evidence,
    Scope,
    TestSuite,
    ToolProvenance,
)
from backend.core.schemas.validation import canonical_sha256, validate_bundle
from backend.core.workflow import utc_now
from backend.language_adapters.cpp.sandbox import (
    CppEvidence,
    CppUnavailable,
    collect_cpp,
    observe_cpp,
    plan_cpp,
)
from backend.language_adapters.csharp.sandbox import (
    CSharpEvidence,
    CSharpUnavailable,
    collect_csharp,
    observe_csharp,
    plan_csharp,
)
from backend.language_adapters.go.sandbox import (
    GoEvidence,
    GoUnavailable,
    collect_go,
    observe_go,
    plan_go,
)
from backend.language_adapters.javascript.sandbox import (
    ComponentUnavailable,
    JstsEvidence,
    observed_report,
)
from backend.language_adapters.javascript.sandbox import (
    collect_evidence as collect_jsts_evidence,
)
from backend.language_adapters.javascript.sandbox import (
    observe_tests as observe_jsts_tests,
)
from backend.language_adapters.javascript.sandbox import (
    plan_tests as jsts_test_plan,
)
from backend.language_adapters.python.sandbox import (
    PythonEvidence,
    PythonTestPlan,
    collect_test_evidence,
)
from backend.language_adapters.python.sandbox import (
    observe_tests as observe_python_tests,
)
from backend.language_adapters.router import UNKNOWN_LANGUAGE, Component, route
from backend.storage.input_validation import MAX_ENTRIES, MAX_TOTAL_BYTES, relative_path
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable, SourceSnapshots
from backend.storage.state_schema import runs

from ..test_adapters.java_evidence import PilotEvidence, pilot_evidence
from ..test_adapters.java_pilot import (
    CHARACTERIZATION_TEST,
    FIXED_TEST,
    POM,
    SOURCE,
    SOURCE_SHA256,
    UPLOADED_POM,
    UPLOADED_SOURCE,
    verified_inputs,
)
from ..test_adapters.java_pilot import command as java_command
from ..test_adapters.java_reports import observed_tests
from .docker import DockerSandbox, RuntimeResult

Operation = Literal["build", "test", "characterize"]
_MAX_MESSAGE = 12 * 1024 * 1024
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class FrozenTests:
    """An existing suite and exact UTF-8 manifest supplied by the trusted caller."""

    suite: TestSuite
    manifest: bytes

    def verify(self, files: dict[str, bytes]) -> dict[str, str]:
        if (
            not self.suite.id.startswith("suite:") or not self.suite.case_ids
            or len(self.manifest) > 128 * 1024
            or sha256(self.manifest).hexdigest() != self.suite.sha256
        ):
            raise SnapshotCorrupt("Frozen test manifest differs from its sealed identity.")
        try:
            entries = json.loads(self.manifest)["files"]
            if not isinstance(entries, list) or not 0 < len(entries) <= MAX_ENTRIES:
                raise ValueError
            frozen = {}
            for item in entries:
                path, digest = item["path"], item["sha256"]
                if (
                    relative_path(path) != path or path in frozen
                    or not _SHA256.fullmatch(digest)
                    or sha256(files[path]).hexdigest() != digest
                ):
                    raise ValueError
                frozen[path] = digest
        except (KeyError, TypeError, ValueError, RecursionError):
            raise SnapshotCorrupt("Frozen test files differ from their sealed hashes.") from None
        return frozen


@dataclass(frozen=True)
class SandboxOutcome:
    result: RuntimeResult
    receipt: bytes
    evidence: ContractBundle | None
    java: PilotEvidence | None = None
    python: PythonEvidence | None = None
    jsts: JstsEvidence | None = None
    csharp: CSharpEvidence | None = None
    go: GoEvidence | None = None
    cpp: CppEvidence | None = None


class SandboxWorker:
    """Trusted consumer of source snapshots; the Docker process owns dynamic execution."""

    def __init__(
        self, snapshots: SourceSnapshots, runtime: DockerSandbox, consent_version: str | None
    ):
        self.snapshots = snapshots
        self.runtime = runtime
        self.consent_version = consent_version

    def execute(
        self,
        *,
        actor_id: str,
        scope: Scope,
        operation: Operation,
        argv: tuple[str, ...],
        frozen: FrozenTests | None = None,
        java_pilot: bool = False,
        characterization: bytes | None = None,
        baseline_scope: Scope | None = None,
        python_component: Component | None = None,
        jsts_component: Component | None = None,
        csharp_component: Component | None = None,
        go_component: Component | None = None,
        cpp_component: Component | None = None,
        java_component: Component | None = None,
    ) -> SandboxOutcome:
        manifest_hash = source_hash = command_hash = frozen_hash = None
        result = RuntimeResult("NOT_RUN", "RUN_PRECONDITION_FAILED")
        operation_name = operation if operation in ("build", "test", "characterize") else None
        java_hashes = None
        java_paths = None
        component_source_hash = None
        python_plan = None
        jsts_plan = None
        dotnet_plan = None
        go_plan = None
        cpp_plan = None
        comparison_baseline = None
        try:
            if java_component is not None and (
                not java_pilot or java_component.language != "JAVA"
                or operation not in ("characterize", "test") or baseline_scope is not None
            ):
                return _outcome(scope, operation_name, result)
            if java_pilot:
                if argv or (operation == "characterize" and frozen is not None):
                    return _outcome(scope, operation_name, result)
                argv = java_command(operation)
            if python_component is not None and (
                argv or java_pilot or operation != "test" or python_component.language != "PYTHON"
            ):
                return _outcome(scope, operation_name, result)
            if jsts_component is not None and (
                argv or java_pilot or python_component is not None or operation != "test"
                or jsts_component.language not in ("JAVASCRIPT", "TYPESCRIPT")
            ):
                return _outcome(scope, operation_name, result)
            if csharp_component is not None and (
                argv or java_pilot or python_component is not None or jsts_component is not None
                or operation not in ("build", "test") or csharp_component.language != "CSHARP"
            ):
                return _outcome(scope, operation_name, result)
            if go_component is not None and (
                argv or java_pilot or python_component is not None or jsts_component is not None
                or csharp_component is not None or operation not in ("build", "test")
                or go_component.language != "GO"
            ):
                return _outcome(scope, operation_name, result)
            if cpp_component is not None and (
                argv or java_pilot or any(item is not None for item in (
                    python_component, jsts_component, csharp_component, go_component,
                )) or operation not in ("build", "test") or cpp_component.language != "CPP"
            ):
                return _outcome(scope, operation_name, result)
            supplied_component = any(component is not None for component in
                                     (python_component, jsts_component, csharp_component,
                                      go_component, cpp_component))
            if (
                operation_name is None or (not supplied_component and not _valid_command(argv))
                or (not java_pilot and operation == "characterize")
                or (not java_pilot and characterization is not None)
                or (baseline_scope is not None and (not java_pilot or operation != "test"))
            ):
                return _outcome(scope, operation_name, result)
            if not supplied_component:
                command_hash = canonical_sha256(list(argv))
            if not self.consent_version:
                result = RuntimeResult("UNAVAILABLE", "SANDBOX_NOT_CONFIGURED")
            elif (operation == "test" or csharp_component is not None
                  or go_component is not None or cpp_component is not None) and frozen is None:
                result = RuntimeResult("NOT_RUN", "FROZEN_TESTS_REQUIRED")
            else:
                metadata = self.snapshots.describe(actor_id, scope.version_id)
                if self._authorized(actor_id, scope, metadata):
                    with self.snapshots.workspace(actor_id, scope.version_id, "candidate") as work:
                        if work.baseline_sha256 != scope.baseline_sha256:
                            raise SnapshotCorrupt("Run baseline changed.")
                        manifest_hash = work.baseline_sha256
                        entries = metadata["manifest"]["files"]
                        files, source_hash = _verified_workspace(work.path, entries)
                        if java_component is not None:
                            java_paths = _java_component_paths(java_component, metadata["manifest"])
                            files = {path: files[path] for path in java_paths}
                            component_source_hash = canonical_sha256([
                                {"path": path, "sha256": sha256(files[path]).hexdigest()}
                                for path in sorted(files)
                            ])
                        if java_pilot:
                            files, java_hashes = _pilot_inputs(files, operation, characterization)
                        frozen_files = frozen.verify(files) if frozen is not None else {}
                        if java_pilot and frozen is not None:
                            expected_files = set(files) & {FIXED_TEST, CHARACTERIZATION_TEST}
                            ids = json.loads(frozen.manifest).get("case_ids")
                            if set(frozen_files) != expected_files or ids != frozen.suite.case_ids:
                                raise SnapshotCorrupt("Pilot suite inventory differs from seal.")
                        protected = java_hashes if java_hashes is not None else frozen_files
                        if python_component is not None:
                            if json.loads(frozen.manifest).get("case_ids") != frozen.suite.case_ids:
                                raise SnapshotCorrupt("Python suite case IDs differ from the seal.")
                            python_plan = _python_plan(
                                python_component, metadata, files, frozen_files,
                            )
                            routed = route(metadata["manifest"])
                            files = {
                                item.path: files[item.path] for item in routed.files
                                if item.component_id == python_component.component_id
                                or (item.component_root == python_component.root
                                    and item.status == UNKNOWN_LANGUAGE)
                            }
                            component_source_hash = canonical_sha256([
                                {"path": path, "sha256": sha256(files[path]).hexdigest()}
                                for path in sorted(files)
                            ])
                            argv = python_plan.command()
                            if not _valid_command(argv):
                                return _outcome(scope, operation_name, RuntimeResult(
                                    "NOT_RUN", "PYTHON_TEST_PLAN_TOO_LARGE",
                                ))
                            command_hash = canonical_sha256(list(argv))
                            protected = {**frozen_files, **{
                                path: sha256(files[path]).hexdigest()
                                for path in python_plan.coverage_paths
                            }}
                        if jsts_component is not None:
                            if (
                                jsts_component not in route(metadata["manifest"]).components
                                or json.loads(frozen.manifest).get("case_ids")
                                != frozen.suite.case_ids
                            ):
                                raise SnapshotCorrupt("JS/TS scope or suite differs from its seal.")
                            jsts_plan = jsts_test_plan(jsts_component, files, frozen_files)
                            argv = jsts_plan.command()
                            if not _valid_command(argv):
                                raise ComponentUnavailable("JSTS_TEST_PLAN_TOO_LARGE")
                            command_hash = canonical_sha256(list(argv))
                            files = {path: files[path] for path in (
                                *jsts_plan.tests, *jsts_plan.sources,
                                jsts_plan.manifest_path, jsts_plan.lock_path,
                            )}
                            protected = {
                                path: sha256(raw).hexdigest() for path, raw in files.items()
                            }
                        if csharp_component is not None:
                            if (
                                csharp_component not in route(metadata["manifest"]).components
                                or json.loads(frozen.manifest).get("case_ids")
                                != frozen.suite.case_ids
                            ):
                                raise SnapshotCorrupt("C# scope or suite differs from its seal.")
                            dotnet_plan = plan_csharp(csharp_component, files, frozen_files)
                            argv = dotnet_plan.command(operation)
                            command_hash = canonical_sha256(list(argv))
                            files = dotnet_plan.files
                            protected = {
                                path: sha256(raw).hexdigest() for path, raw in files.items()
                            }
                        if go_component is not None:
                            if (
                                go_component not in route(metadata["manifest"]).components
                                or json.loads(frozen.manifest).get("case_ids")
                                != frozen.suite.case_ids
                            ):
                                raise SnapshotCorrupt("Go scope or suite differs from its seal.")
                            go_plan = plan_go(go_component, files, frozen_files)
                            argv = go_plan.command(operation)
                            command_hash = canonical_sha256(list(argv))
                            files = go_plan.files
                            protected = {
                                path: sha256(raw).hexdigest() for path, raw in files.items()
                            }
                        if cpp_component is not None:
                            if (
                                cpp_component not in route(metadata["manifest"]).components
                                or json.loads(frozen.manifest).get("case_ids")
                                != frozen.suite.case_ids
                            ):
                                raise SnapshotCorrupt("C++ scope or suite differs from its seal.")
                            cpp_plan = plan_cpp(cpp_component, files, frozen_files)
                            argv = cpp_plan.command(operation)
                            command_hash = canonical_sha256(list(argv))
                            files = cpp_plan.files
                            protected = {
                                path: sha256(raw).hexdigest() for path, raw in files.items()
                            }
                        frozen_hash = frozen.suite.sha256 if frozen is not None else None
                        if (
                            baseline_scope is not None and java_hashes is not None
                            and java_hashes[SOURCE] != SOURCE_SHA256
                        ):
                            # Characterization authorizes the run and checks sealed V0.
                            comparison_baseline = self.execute(
                                actor_id=actor_id, scope=baseline_scope, operation="characterize",
                                argv=(), java_pilot=True, characterization=characterization,
                            ).evidence
                        collect_java = java_pilot and operation != "build"
                        collect_python = python_plan is not None
                        message = _encode(
                            argv, files, protected, collect_java_reports=collect_java,
                            collect_python_reports=collect_python,
                            collect_jsts_reports=jsts_plan is not None,
                            collect_csharp_reports=dotnet_plan is not None,
                            collect_go_reports=go_plan is not None,
                            collect_cpp_reports=cpp_plan is not None,
                        )
                        if collect_java:
                            result = self.runtime.execute(message, collect_java_reports=True)
                        elif collect_python:
                            result = self.runtime.execute(message, collect_python_reports=True)
                        elif jsts_plan is not None:
                            result = self.runtime.execute(message, collect_jsts_reports=True)
                        elif dotnet_plan is not None:
                            result = self.runtime.execute(message, collect_csharp_reports=True)
                        elif go_plan is not None:
                            result = self.runtime.execute(message, collect_go_reports=True)
                        elif cpp_plan is not None:
                            result = self.runtime.execute(message, collect_cpp_reports=True)
                        else:
                            result = self.runtime.execute(message)
                        if result.reason == "COMMAND_EXITED_NONZERO":
                            reason = (
                                "BUILD_COMMAND_NONZERO" if operation == "build"
                                else "TEST_COMMAND_NONZERO"
                            )
                            result = replace(result, reason=reason)
                        after, after_hash = _verified_workspace(work.path, entries)
                        if after_hash != source_hash:
                            raise SnapshotCorrupt("The derivative source changed.")
                        if frozen is not None:
                            if java_paths is not None:
                                after = {path: after[path] for path in java_paths}
                            if java_pilot:
                                after, _ = _pilot_inputs(after, operation, characterization)
                            frozen.verify(after)
        except (ComponentUnavailable, CSharpUnavailable, GoUnavailable, CppUnavailable) as error:
            result = RuntimeResult("NOT_RUN", str(error))
        except (SnapshotCorrupt, OSError, KeyError, TypeError, ValueError, RecursionError):
            result = RuntimeResult("FAILED", "SOURCE_OR_FROZEN_INTEGRITY")
            manifest_hash = source_hash = frozen_hash = None
        except SnapshotUnavailable:
            result = RuntimeResult("NOT_RUN", "RUN_PRECONDITION_FAILED")
            manifest_hash = source_hash = frozen_hash = None
        except SQLAlchemyError:
            result = RuntimeResult("UNAVAILABLE", "SOURCE_STORE_UNAVAILABLE")
            manifest_hash = source_hash = frozen_hash = None
        suite = frozen.suite if frozen is not None else None
        tests = (
            observed_tests(result, operation, suite.case_ids if suite else None)
            if java_pilot and manifest_hash and java_hashes and command_hash else None
        )
        python_tests = (
            observe_python_tests(result, suite) if python_plan and suite and manifest_hash else None
        )
        behavior_status = tests.outcome if tests is not None else "UNVERIFIED"
        if python_tests is not None:
            behavior_status = python_tests[0]["outcome"]
        report = observed_report(result) if jsts_plan and manifest_hash else {}
        jsts_tests = observe_jsts_tests(report, suite, result) if report and suite else None
        if jsts_tests:
            behavior_status = jsts_tests["outcome"]
        dotnet_facts = None
        if dotnet_plan is not None and manifest_hash and suite:
            dotnet_facts = observe_csharp(result, dotnet_plan, suite, operation)
            behavior_status = dotnet_facts["test"]["outcome"]
            if dotnet_facts["reason"]:
                result = replace(result, reason=dotnet_facts["reason"])
        go_facts = None
        if go_plan is not None and manifest_hash and suite:
            go_facts = observe_go(result, go_plan, suite, operation)
            behavior_status = go_facts["test"]["outcome"]
            if go_facts["reason"]:
                result = replace(result, reason=go_facts["reason"])
        cpp_facts = None
        if cpp_plan is not None and manifest_hash and suite:
            cpp_facts = observe_cpp(result, cpp_plan, suite, operation)
            behavior_status = cpp_facts["test"]["outcome"]
            if cpp_facts["reason"]:
                result = replace(result, reason=cpp_facts["reason"])
        outcome = _outcome(
            scope, operation_name, result, command_hash, manifest_hash,
            (component_source_hash or source_hash) if manifest_hash else None, frozen_hash,
            behavior_status=behavior_status,
        )
        if tests is not None and outcome.evidence is not None:
            java = pilot_evidence(
                outcome.evidence, result, operation, command_hash, java_hashes, suite, tests,
                baseline=java_hashes[SOURCE] == SOURCE_SHA256,
                comparison_baseline=comparison_baseline,
            )
            if java_component is not None:
                records = [
                    record.model_copy(update={"component_id": java_component.component_id})
                    if isinstance(record, Capability) else record
                    for record in java.bundle.records
                ]
                java = replace(java, bundle=validate_bundle(
                    java.bundle.model_copy(update={"records": records}),
                ))
            return replace(outcome, evidence=java.bundle, java=java)
        if python_plan is not None and outcome.evidence is not None and suite and command_hash:
            python = collect_test_evidence(
                outcome.evidence, result, python_plan, suite, command_hash, python_tests,
            )
            return replace(outcome, evidence=python.bundle, python=python)
        if jsts_plan is not None and outcome.evidence is not None and suite and command_hash:
            jsts = collect_jsts_evidence(
                outcome.evidence, result, jsts_plan, suite, command_hash, report, jsts_tests,
            )
            return replace(outcome, evidence=jsts.bundle, jsts=jsts)
        if dotnet_facts is not None and outcome.evidence is not None:
            csharp = collect_csharp(outcome.evidence, dotnet_plan, suite, operation,
                                    command_hash, dotnet_facts)
            return replace(outcome, evidence=csharp.bundle, csharp=csharp)
        if go_facts is not None and outcome.evidence is not None:
            go = collect_go(outcome.evidence, go_plan, suite, operation, command_hash, go_facts)
            return replace(outcome, evidence=go.bundle, go=go)
        if cpp_facts is not None and outcome.evidence is not None:
            cpp = collect_cpp(outcome.evidence, cpp_plan, suite, operation, command_hash, cpp_facts)
            return replace(outcome, evidence=cpp.bundle, cpp=cpp)
        return outcome

    def _authorized(self, actor_id: str, scope: Scope, metadata: dict) -> bool:
        if (
            metadata["project_id"] != scope.project_id
            or metadata["manifest_sha256"] != scope.baseline_sha256
            or not any(
                item["kind"] == "dynamic_execution" and item["granted"] is True
                and item["actor_id"] == actor_id and item["policy_version"] == self.consent_version
                for item in metadata["consents"]
            )
        ):
            return False
        with self.snapshots.engine.connect() as database:
            return database.scalar(
                select(runs.c.id).where(
                    runs.c.id == scope.run_id,
                    runs.c.analysis_id == scope.analysis_id,
                    runs.c.actor_id == actor_id,
                    runs.c.v0_id == scope.version_id,
                    runs.c.source_revision == scope.source_revision,
                )
            ) == scope.run_id


def _java_component_paths(component: Component, manifest: dict) -> set[str]:
    if component not in route(manifest).components:
        raise SnapshotCorrupt("Java component does not match the verified manifest.")
    paths = set(component.paths)
    if UPLOADED_SOURCE in paths and SOURCE not in paths:
        descriptor = UPLOADED_POM
    elif SOURCE in paths and UPLOADED_SOURCE not in paths:
        descriptor = POM
    else:
        raise SnapshotCorrupt("The Java component does not identify one sealed pilot source.")
    if {POM, UPLOADED_POM} <= {entry["path"] for entry in manifest["files"]}:
        raise SnapshotCorrupt("Ambiguous Java pilot descriptors.")
    # The original pilot validator still requires the exact source, POM and fixed test.
    return paths | {descriptor, FIXED_TEST}


def _pilot_inputs(files, operation, characterization):
    # Map the editable uploaded path into the container's sealed pilot layout.
    # V0 identity and the source receipt continue to use the uploaded inventory.
    aliases = {UPLOADED_SOURCE: SOURCE, UPLOADED_POM: POM}
    if any(alias in files and canonical in files for alias, canonical in aliases.items()):
        raise SnapshotCorrupt("Ambiguous Java pilot input paths.")
    files = {aliases.get(path, path): raw for path, raw in files.items()}
    return verified_inputs(files, operation, characterization)


def _python_plan(component: Component, metadata: dict, files: dict, frozen: dict) -> PythonTestPlan:
    if (
        component not in route(metadata["manifest"]).components
        or not frozen or not frozen.keys() <= set(component.paths)
        or any(path.split("/", 1)[0] == ".genesis-python-results" for path in files)
    ):
        raise SnapshotCorrupt("Python test inputs do not match the routed component and seal.")
    return PythonTestPlan(component, tuple(sorted(frozen)))


def _valid_command(argv: tuple[str, ...]) -> bool:
    return (
        isinstance(argv, tuple) and 0 < len(argv) <= 64
        and all(isinstance(arg, str) and "\0" not in arg for arg in argv)
        and bool(argv[0])
        and sum(len(arg.encode("utf-8")) for arg in argv) <= 16 * 1024
    )


def _verified_workspace(root: Path, inventory: list[dict]) -> tuple[dict[str, bytes], str]:
    if not 0 < len(inventory) <= MAX_ENTRIES:
        raise SnapshotCorrupt("Invalid derivative inventory.")
    files = {}
    hashes = []
    remaining = MAX_TOTAL_BYTES
    for item in inventory:
        path, size, digest = item["path"], item["size"], item["sha256"]
        if relative_path(path) != path or path in files or not 0 <= size <= remaining:
            raise SnapshotCorrupt("Invalid derivative entry.")
        parts = path.split("/")
        target = root
        for part in parts[:-1]:
            target = target / part
            if not stat.S_ISDIR(target.lstat().st_mode) or target.is_junction():
                raise SnapshotCorrupt("Invalid derivative directory.")
        target = target / parts[-1]
        if not stat.S_ISREG(target.lstat().st_mode):
            raise SnapshotCorrupt("Invalid derivative file.")
        with target.open("rb") as stream:
            data = stream.read(size + 1)
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise SnapshotCorrupt("The derivative differs from the source manifest.")
        files[path] = data
        hashes.append({"path": path, "sha256": digest})
        remaining -= size
    return files, canonical_sha256(sorted(hashes, key=lambda item: item["path"]))


def _encode(
    argv: tuple[str, ...], files: dict[str, bytes], frozen: dict[str, str], *,
    collect_java_reports: bool = False, collect_python_reports: bool = False,
    collect_jsts_reports: bool = False, collect_csharp_reports: bool = False,
    collect_go_reports: bool = False,
    collect_cpp_reports: bool = False,
) -> bytes:
    data = json.dumps(
        {"argv": argv, "files": {path: base64.b64encode(content).decode("ascii")
                                 for path, content in files.items()}, "frozen": frozen,
         "java_reports": collect_java_reports, "python_reports": collect_python_reports,
         "jsts_reports": collect_jsts_reports,
         **({"csharp_reports": True} if collect_csharp_reports else {}),
         **({"go_reports": True} if collect_go_reports else {}),
         **({"cpp_reports": True} if collect_cpp_reports else {})},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(data) > _MAX_MESSAGE:
        raise SnapshotCorrupt("The sandbox input exceeds the transport limit.")
    return struct.pack("!I", len(data)) + data


def _outcome(
    scope: Scope,
    operation: Operation | None,
    result: RuntimeResult,
    command: str | None = None,
    manifest: str | None = None,
    source: str | None = None,
    frozen: str | None = None,
    *,
    behavior_status: str = "UNVERIFIED",
) -> SandboxOutcome:
    recorded = utc_now()
    receipt = rfc8785.dumps({
        "run_id": scope.run_id, "version_id": scope.version_id, "analysis_id": scope.analysis_id,
        "source_revision": scope.source_revision, "source_sha256": source,
        "manifest_sha256": manifest, "frozen_suite_sha256": frozen,
        "environment_sha256": result.environment_sha256, "engine_version": result.engine_version,
        "image_id": result.image_id, "duration_ms": result.duration_ms,
        "operation": operation, "command_sha256": command, "recorded_at": recorded,
        "execution_status": result.status, "reason": result.reason,
        "container_exit_code": result.container_exit_code, "behavior_status": behavior_status,
    })
    if manifest is None:
        return SandboxOutcome(result, receipt, None)
    digest = sha256(receipt).hexdigest()
    completed = result.status in ("COMPLETED", "FAILED") and result.container_exit_code is not None
    artifact = Artifact(
        id=f"artifact:{digest}", sha256=digest, media_type="application/json",
        redaction="NO_SENSITIVE_CONTENT",
    )
    evidence = Evidence(
        schema_version="1.0.0", kind="Evidence", id=f"evidence:{digest}", scope=scope,
        subject_sha256=manifest, recorded_at=recorded, producer_kind="DETERMINISTIC_TOOL",
        actor_id=None, tool=ToolProvenance(
            tool_id="docker-isolated-worker", version=result.engine_version,
            version_reason=None if result.engine_version else "Engine version not observed.",
            config_sha256=result.environment_sha256,
            config_reason=None if result.environment_sha256 else "Runtime settings not verified.",
        ), rule_id=None, model=None, artifact_id=artifact.id, location_ids=[], symbol_ids=[],
        verification="VERIFIED" if completed else "UNAVAILABLE",
        confidence=Confidence(value=None, reason="Receipt records execution facts only."),
        redaction=artifact.redaction,
    )
    bundle = validate_bundle(ContractBundle(
        schema_version="1.0.0", mode="INTERCHANGE", scope=scope, files=[],
        artifacts=[artifact], test_suites=[], attempts=[], records=[evidence],
    ))
    return SandboxOutcome(result, receipt, bundle)
