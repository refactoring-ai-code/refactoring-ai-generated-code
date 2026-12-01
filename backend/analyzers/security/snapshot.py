"""Bind raw V0 bytes to their manifest and to a canonical Git tree object."""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha1, sha256
from pathlib import Path
from uuid import uuid4

import rfc8785

from backend.core.schemas.models import Scope, portable_path
from backend.storage.input_validation import MAX_ENTRIES, MAX_FILE_BYTES, MAX_TOTAL_BYTES


class InvalidSnapshot(ValueError):
    """The derivative cannot substantiate the registered source snapshot."""


def verify_sources(root: Path, manifest: dict, manifest_sha256: str) -> dict[str, bytes]:
    if sha256(rfc8785.dumps(manifest)).hexdigest() != manifest_sha256:
        raise InvalidSnapshot("Source manifest integrity check failed.")
    sources: dict[str, bytes] = {}
    total = 0
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise InvalidSnapshot("No-follow source reads are unavailable on this platform.")
    flags = os.O_RDONLY | os.O_NOFOLLOW
    try:
        root_fd = os.open(root, flags | os.O_DIRECTORY)
        try:
            files = manifest["files"]
            if len(files) > MAX_ENTRIES:
                raise ValueError
            for item in files:
                path = portable_path(item["path"])
                length = item["size"]
                total += length
                if path in sources or not 0 <= length <= MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
                    raise ValueError
                sources[path] = _read(root_fd, path, length, flags)
                if sha256(sources[path]).hexdigest() != item["sha256"]:
                    raise ValueError
        finally:
            os.close(root_fd)
    except (KeyError, OSError, TypeError, ValueError):
        raise InvalidSnapshot("Source file integrity check failed.") from None
    return sources


def _read(root_fd: int, path: str, length: int, flags: int) -> bytes:
    directory = os.dup(root_fd)
    try:
        *folders, name = path.split("/")
        for folder in folders:
            child = os.open(folder, flags | os.O_DIRECTORY, dir_fd=directory)
            os.close(directory)
            directory = child
        file = os.open(name, flags | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(file, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != length:
                raise ValueError
            payload = source.read(length + 1)
        if len(payload) != length:
            raise ValueError
        return payload
    finally:
        os.close(directory)


def identifier(prefix: str, *values: str) -> str:
    joined = "\0".join(values).encode("utf-8")
    return f"{prefix}:{sha256(joined).hexdigest()}"


def _git_object(kind: bytes, data: bytes) -> bytes:
    prefix = kind + b" " + str(len(data)).encode("ascii") + b"\0"
    return sha1(prefix + data, usedforsecurity=False).digest()


def git_tree_id(sources: Mapping[str, bytes]) -> str:
    """Return the canonical Git object ID; no checkout or Git metadata is changed."""
    tree = {}
    for path, payload in sources.items():
        *parents, name = portable_path(path).split("/")
        node = tree
        for parent in parents:
            node = node.setdefault(parent, {})
        node[name] = _git_object(b"blob", payload)

    def tree_object(node: dict) -> bytes:
        entries = []
        for name, item in node.items():
            key = name.encode("utf-8")
            if isinstance(item, dict):
                entries.append((key + b"/", b"40000 " + key + b"\0" + tree_object(item)))
            else:
                entries.append((key, b"100644 " + key + b"\0" + item))
        return _git_object(b"tree", b"".join(value for _, value in sorted(entries)))

    return tree_object(tree).hex()


def snapshot_scope(description: dict, sources: Mapping[str, bytes]) -> Scope:
    return Scope(
        project_id=description["project_id"],
        version_id=description["version_id"],
        analysis_id=f"analysis:{uuid4().hex}",
        run_id=f"run:{uuid4().hex}",
        source_revision=git_tree_id(sources),
        baseline_sha256=description["manifest_sha256"],
    )


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
