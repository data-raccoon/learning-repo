#!/usr/bin/env python3
"""Run yt-clip-extraction with fresh cookies from the live Edge session."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from edge_cookie_bridge import BridgeError, request_cookies, write_netscape_cookie_file


INITIATIVE_DIR = Path(__file__).resolve().parent
DEFAULT_EXTRACTOR = INITIATIVE_DIR.parent / "yt-clip-extraction" / "extract_pictures.py"


def parse_args() -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(
        description="Extract YouTube pictures using the live authenticated Edge session."
    )
    parser.add_argument("source", help="HTTPS YouTube video URL")
    parser.add_argument(
        "--extractor",
        type=Path,
        default=DEFAULT_EXTRACTOR,
        help="Path to extract_pictures.py",
    )
    parser.add_argument(
        "--bridge-timeout",
        type=float,
        default=20.0,
        help="Seconds to wait for the Edge bridge (default: 20)",
    )
    return parser.parse_known_args()


def _erase_and_remove(path: Path) -> None:
    try:
        if path.is_file():
            with path.open("r+b") as file:
                file.write(b"\0" * path.stat().st_size)
                file.flush()
                os.fsync(file.fileno())
    finally:
        path.unlink(missing_ok=True)


def main() -> int:
    args, extractor_args = parse_args()
    if any(
        option == "--cookies-file"
        or option == "--cookies-from-browser"
        or option.startswith("--cookies-file=")
        or option.startswith("--cookies-from-browser=")
        for option in extractor_args
    ):
        raise SystemExit("Cookie options are managed by the Edge bridge")
    if not any(
        option == "--youtube-player-client"
        or option.startswith("--youtube-player-client=")
        for option in extractor_args
    ):
        extractor_args.extend(["--youtube-player-client", "mweb"])
    if not any(
        option == "--http-chunk-size"
        or option.startswith("--http-chunk-size=")
        for option in extractor_args
    ):
        extractor_args.extend(["--http-chunk-size", "10M"])
    if not any(
        option == "--download-dir" or option.startswith("--download-dir=")
        for option in extractor_args
    ):
        extractor_args.extend(["--download-dir", "work/edge-downloads"])
    if not args.extractor.is_file():
        raise SystemExit(f"Extractor not found: {args.extractor}")

    try:
        cookies = request_cookies(args.source, args.bridge_timeout)
    except (BridgeError, ValueError) as error:
        raise SystemExit(f"Edge authentication failed: {error}") from error
    if not cookies:
        raise SystemExit("Edge returned no cookies for this YouTube URL")

    temporary = tempfile.NamedTemporaryFile(
        prefix="yt-edge-session-", suffix=".txt", delete=False
    )
    cookie_path = Path(temporary.name)
    temporary.close()
    try:
        cookie_count = write_netscape_cookie_file(cookie_path, cookies)
        if cookie_count == 0:
            raise SystemExit("Edge returned no usable YouTube cookies")
        print(f"Received {cookie_count} YouTube cookies from Edge for this run.")
        command = [
            sys.executable,
            str(args.extractor),
            args.source,
            "--cookies-file",
            str(cookie_path),
            *extractor_args,
        ]
        return subprocess.run(
            command,
            check=False,
            cwd=args.extractor.resolve().parent,
        ).returncode
    finally:
        _erase_and_remove(cookie_path)


if __name__ == "__main__":
    raise SystemExit(main())
