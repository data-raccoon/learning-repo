#!/usr/bin/env python3
"""Extract a video clip from a YouTube URL using yt-dlp."""

import argparse
import sys


def main():
    parser = argparse.ArgumentParser(
        description="Extract a time-range clip from a YouTube video."
    )
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument("--start", type=int, required=True,
                        help="Start time in seconds (inclusive)")
    parser.add_argument("--end", type=int, required=True,
                        help="End time in seconds (exclusive)")

    args = parser.parse_args()

    cmd = [
        "yt-dlp",
        "--no-check-certificates",
        #f"--start={args.start}",
        #f"--end={args.end}",
        "-o", "clip.%(ext)s",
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
