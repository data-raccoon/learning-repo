from __future__ import annotations

import csv
import hashlib
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


STATE_FIELDS = [
    "source_file",
    "sha256",
    "size_bytes",
    "modified_utc",
    "status",
    "first_seen_utc",
    "last_seen_utc",
    "last_processed_utc",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def file_metadata(path: Path, source_root: Path) -> dict[str, str]:
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "source_file": str(path.relative_to(source_root)),
        "sha256": digest.hexdigest(),
        "size_bytes": str(stat.st_size),
        "modified_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc)
        .replace(microsecond=0)
        .isoformat(),
    }


def load_state(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return {
            row["source_file"]: row
            for row in csv.DictReader(stream, delimiter=";")
            if row.get("source_file")
        }


def change_kind(metadata: dict[str, str], previous: dict[str, str] | None) -> str:
    if previous is None:
        return "neu"
    return "unverändert" if previous.get("sha256") == metadata["sha256"] else "geändert"


def state_row(
    metadata: dict[str, str],
    previous: dict[str, str] | None,
    status: str,
    seen_at: str,
) -> dict[str, str]:
    return {
        **metadata,
        "status": status,
        "first_seen_utc": (previous or {}).get("first_seen_utc") or seen_at,
        "last_seen_utc": seen_at,
        "last_processed_utc": seen_at,
    }


def write_state(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            prefix=path.name + ".",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=STATE_FIELDS, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda row: row["source_file"]))
        os.replace(temporary_path, path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
