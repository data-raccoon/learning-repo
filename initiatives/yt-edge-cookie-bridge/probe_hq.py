#!/usr/bin/env python3
"""Perform an isolated authenticated HQ yt-dlp transfer probe."""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg

from edge_cookie_bridge import BridgeError, request_cookies, write_netscape_cookie_file


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="HTTPS YouTube video URL")
    parser.add_argument(
        "--seconds",
        type=int,
        default=90,
        help="Seconds from the start to transfer (default: 90)",
    )
    parser.add_argument(
        "--format",
        default="bv[vcodec^=avc1]",
        help="yt-dlp format selector (default: best H.264 video-only)",
    )
    parser.add_argument(
        "--player-client",
        default="mweb",
        help="YouTube player client (default: mweb)",
    )
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")

    try:
        cookies = request_cookies(args.url)
    except (BridgeError, ValueError) as error:
        parser.error(str(error))

    with tempfile.TemporaryDirectory(prefix="yt-edge-hq-probe-") as directory:
        root = Path(directory)
        cookie_path = root / "session.cookies.txt"
        output_template = root / "probe.%(ext)s"
        cookie_count = write_netscape_cookie_file(cookie_path, cookies)
        print(
            f"Testing {args.seconds}s with {cookie_count} live Edge cookies; "
            "all output is isolated in a temporary directory.",
            flush=True,
        )
        command = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-playlist",
            "--cookies",
            str(cookie_path),
            "--ffmpeg-location",
            imageio_ffmpeg.get_ffmpeg_exe(),
            "--extractor-args",
            f"youtube:player_client={args.player_client}",
            "--format",
            args.format,
            "--download-sections",
            f"*0-{args.seconds}",
            "--http-chunk-size",
            "10M",
            "--retries",
            "2",
            "--fragment-retries",
            "2",
            "--downloader-args",
            "ffmpeg:-loglevel error",
            "--newline",
            "--output",
            str(output_template),
            args.url,
        ]
        completed = subprocess.run(command, check=False)
        if completed.returncode == 0:
            media = [path for path in root.iterdir() if path.name.startswith("probe.")]
            if not media:
                print("yt-dlp reported success but created no probe media", file=sys.stderr)
                return 1
            print(
                "HQ probe succeeded: "
                + ", ".join(f"{path.name} ({path.stat().st_size} bytes)" for path in media)
            )
        return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
