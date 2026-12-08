"""Revalidate and materialize one F10 artifact in its own verified V0 derivative."""

import os
import shutil
import subprocess
from hashlib import sha256
from pathlib import Path

import rfc8785

from backend.core.schemas.models import ChangedFile
from backend.core.schemas.validation import PatchPolicy, path_matches
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits, redact_source, source_allowed, validate_diff
from backend.refactoring.providers import GenerationFailed
from backend.storage.input_validation import MAX_FILE_BYTES, MAX_TOTAL_BYTES


class InvalidCandidate(ValueError):
    """An artifact is inconsistent with its admitted source or scope."""


class ApplyUnavailable(RuntimeError):
    """The local patch tool could not establish applicability."""


def manifest_bytes(files: dict[str, bytes]) -> bytes:
    return rfc8785.dumps([
        {"path": path, "sha256": sha256(raw).hexdigest()} for path, raw in sorted(files.items())
    ])


def verify_candidate(
    sources: dict[str, bytes], draft: PatchDraft, policy: PatchPolicy, limits: Limits,
) -> list[ChangedFile]:
    candidate = draft.candidate
    if (
        not 0 < len(draft.diff) <= limits.diff_bytes
        or draft.artifact.media_type != "text/x-diff"
        or draft.artifact.redaction != "MASKED"
        or sha256(draft.diff).hexdigest() != candidate.diff_sha256
        or draft.attempt.execution_status != "COMPLETED"
        or draft.artifact.id not in draft.attempt.artifact_ids
        or candidate.output_snapshot_sha256 is not None
        or candidate.validation_ids
    ):
        raise InvalidCandidate("PATCH_ARTIFACT_INVALID")

    identities = {file.path: file for file in policy.expected_files}
    protected = PatchPolicy(policy.expected_scope, (), (), ()).protected_paths + (
        policy.protected_paths
    )
    allowed = {}
    for path in candidate.allowed_paths:
        file = identities.get(path)
        if (
            file is None or path not in sources or not path_matches(path, policy.allowed_paths)
            or not source_allowed(file, protected)
        ):
            raise InvalidCandidate("PATCH_SCOPE_INVALID")
        try:
            allowed[path] = redact_source(file, sources[path], frozenset())
        except GenerationFailed:
            raise InvalidCandidate("PATCH_SOURCE_INVALID") from None
    try:
        # F10 writes one tab on canonical file headers and retains each file's original EOL.
        lines = draft.diff.decode("utf-8").replace("\r\n", "\n").split("\n")
        normalized = "\n".join(
            line.removesuffix("\t") if line.startswith(("--- a/", "+++ b/")) else line
            for line in lines
        )
        canonical, changes = validate_diff(normalized, allowed, limits)
    except (GenerationFailed, UnicodeError):
        raise InvalidCandidate("PATCH_DIFF_INVALID") from None
    if not changes or draft.diff != canonical or candidate.changed_files != changes:
        raise InvalidCandidate("PATCH_FILE_HASHES_INVALID")

    return changes


def apply_candidate(
    root: Path, sources: dict[str, bytes], draft: PatchDraft, policy: PatchPolicy, limits: Limits,
) -> dict[str, bytes]:
    changes = verify_candidate(sources, draft, policy, limits)
    git = shutil.which("git")
    if not git:
        raise ApplyUnavailable("GIT_UNAVAILABLE")
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1",
        GIT_CEILING_DIRECTORIES=str(root.parent),
    )
    command = [git, "-c", f"core.attributesFile={os.devnull}", "apply", "--whitespace=nowarn"]
    try:
        for arguments in (["--check", "-"], ["-"]):
            result = subprocess.run(
                [*command, *arguments], cwd=root, env=env, input=draft.diff,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False,
            )
            if result.returncode:
                raise InvalidCandidate("PATCH_APPLY_FAILED")
        expected = {change.path: change.after_sha256 for change in changes}
        outputs = {}
        for path, original in sources.items():
            target = root.joinpath(*path.split("/"))
            digest = expected.get(path, sha256(original).hexdigest())
            with target.open("rb") as data:
                raw = data.read(MAX_FILE_BYTES + 1)
            if len(raw) > MAX_FILE_BYTES or sha256(raw).hexdigest() != digest:
                raise InvalidCandidate("PATCH_OUTPUT_HASH_INVALID")
            outputs[path] = raw
        if sum(map(len, outputs.values())) > MAX_TOTAL_BYTES:
            raise InvalidCandidate("PATCH_OUTPUT_TOO_LARGE")
    except (OSError, subprocess.TimeoutExpired):
        raise ApplyUnavailable("PATCH_TOOL_UNAVAILABLE") from None
    return outputs
