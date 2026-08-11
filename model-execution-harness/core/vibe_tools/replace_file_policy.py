"""Provider-independent exact-root policy for atomic file replacement."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile


class ReplacePolicyError(ValueError):
    """An attempted replacement violates the bounded write policy."""


def replace_existing_file(file_path: str, content: str) -> dict[str, str | int]:
    target = Path(os.environ["SMALL_CONTEXT_TARGET"]).resolve()
    try:
        write_roots = json.loads(os.environ["SMALL_CONTEXT_WRITE_ROOTS"])
    except (KeyError, json.JSONDecodeError) as exc:
        raise ReplacePolicyError("write-root policy is invalid") from exc
    if type(write_roots) is not list or any(type(item) is not str for item in write_roots):
        raise ReplacePolicyError("write-root policy is invalid")

    candidate = Path(file_path)
    if not candidate.is_absolute():
        raise ReplacePolicyError("file_path must be absolute")
    if candidate.is_symlink():
        raise ReplacePolicyError("symbolic-link targets are not allowed")
    resolved = candidate.resolve()
    try:
        relative = resolved.relative_to(target).as_posix()
    except ValueError as exc:
        raise ReplacePolicyError("file_path escapes the task target") from exc
    admitted = {Path(item.replace("\\", "/")).as_posix() for item in write_roots}
    if relative not in admitted:
        raise ReplacePolicyError("file_path is not an exact admitted write root")
    if not resolved.is_file():
        raise ReplacePolicyError("replace_file requires an existing regular file")

    encoded = content.encode("utf-8")
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{resolved.name}.",
            suffix=".tmp",
            dir=resolved.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, resolved)
    except OSError as exc:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise ReplacePolicyError(f"atomic file replacement failed: {exc}") from exc

    return {
        "file_path": str(resolved),
        "chars": len(content),
        "sha256": hashlib.sha256(encoded).hexdigest(),
    }
