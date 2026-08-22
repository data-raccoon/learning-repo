#!/usr/bin/env python3
"""Process one random queued YouTube video and remove it on success."""

from __future__ import annotations

import argparse
import random
import subprocess
import sys
from pathlib import Path


INITIATIVE_DIR = Path(__file__).resolve().parent
DEFAULT_LIST = INITIATIVE_DIR / "input" / "pictures-todo.txt"
DEFAULT_OUTPUT = INITIATIVE_DIR / "output" / "unique-pictures"
EXTRACTOR = INITIATIVE_DIR / "extract_pictures.py"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract pictures from one random queued YouTube video."
    )
    parser.add_argument(
        "--list",
        dest="list_path",
        type=Path,
        default=DEFAULT_LIST,
        help=f"One video ID per line (default: {DEFAULT_LIST})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Picture output directory (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reprocess a video even if the extractor marked it complete",
    )
    return parser


def read_ids(path: Path) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(f"ID list not found: {path}")
    return [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_ids(path: Path, ids: list[str]) -> None:
    content = "\n".join(ids)
    if content:
        content += "\n"
    path.write_text(content, encoding="utf-8")


def main() -> int:
    args = build_parser().parse_args()
    list_path = args.list_path.resolve()
    output_dir = args.output_dir.resolve()
    ids = read_ids(list_path)
    if not ids:
        print(f"The ID list is empty: {list_path}")
        return 0
    if not EXTRACTOR.is_file():
        raise FileNotFoundError(f"Picture extractor not found: {EXTRACTOR}")

    video_id = random.choice(ids)
    print(f"Starting random video: {video_id}", flush=True)
    command = [
        sys.executable,
        str(EXTRACTOR),
        f"https://www.youtube.com/watch?v={video_id}",
        "--output-dir",
        str(output_dir),
    ]
    if args.force:
        command.append("--force")

    result = subprocess.run(command, cwd=INITIATIVE_DIR)
    if result.returncode != 0:
        print(
            f"Extraction failed for {video_id}; it remains in {list_path}.",
            file=sys.stderr,
        )
        return result.returncode

    write_ids(list_path, [queued_id for queued_id in ids if queued_id != video_id])
    remaining = len(read_ids(list_path))
    print(f"Completed and removed: {video_id}")
    print(f"Remaining queued IDs: {remaining}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(2) from error
