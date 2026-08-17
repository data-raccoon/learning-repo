#!/usr/bin/env python3
"""Extract a video clip from a YouTube URL using yt-dlp."""

import argparse
import sys
from pathlib import Path

import imageio_ffmpeg


def main():
    parser = argparse.ArgumentParser(
        description="Extract a time-range clip from a YouTube video."
    )
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument("--start", type=int, required=True,
                        help="Start time in seconds (inclusive)")
    parser.add_argument("--end", type=int, required=True,
                        help="End time in seconds (exclusive)")
    parser.add_argument("--output-dir", type=Path, default=Path("output/clips"),
                        help="Directory for the extracted clip")

    args = parser.parse_args()

    if args.start < 0:
        parser.error("--start must be zero or greater")
    if args.end <= args.start:
        parser.error("--end must be greater than --start")

    args.output_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "yt-dlp",
        "--no-check-certificates",
        "--no-playlist",
        "--download-sections",
        f"*{args.start}-{args.end}",
        "--ffmpeg-location",
        str(Path(imageio_ffmpeg.get_ffmpeg_exe()).parent),
        "-o", str(args.output_dir / "clip.%(ext)s"),
        args.url,
    ]

    print(f"Extracting {args.start}s → {args.end}s from YouTube...")
    print(" ".join(cmd))
    print()

    import subprocess
    result = subprocess.run(cmd)
    if result.returncode != 0:
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
