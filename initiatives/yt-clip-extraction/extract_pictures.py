#!/usr/bin/env python3
"""Extract one representative picture for every persistent visual scene.

The detector is deliberately conservative. It samples sparsely, compares
temporal medians rather than individual frames, and requires a scene change
to persist. This makes it suitable for videos whose still pictures contain a
repeating 5-6 second lighting animation.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, urlparse

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps


LOW_SIZE = (32, 18)
EDGE_SIZE = (32, 18)
LOW_LENGTH = LOW_SIZE[0] * LOW_SIZE[1]
EDGE_LENGTH = EDGE_SIZE[0] * EDGE_SIZE[1]


def _normalise(values: np.ndarray) -> np.ndarray:
    """Normalize a frame component while ignoring bright flicker outliers."""

    low, high = np.percentile(values, (5, 95))
    if high - low < 1e-6:
        return np.zeros_like(values, dtype=np.float32)
    return np.clip((values - low) / (high - low), 0.0, 1.0).astype(np.float32)


def _descriptor(rgb: np.ndarray) -> np.ndarray:
    """Return a compact, brightness-normalized visual descriptor."""

    image = Image.fromarray(rgb, mode="RGB").resize((96, 54), Image.Resampling.BILINEAR)
    pixels = np.asarray(image, dtype=np.float32) / 255.0
    gray = (
        0.299 * pixels[:, :, 0]
        + 0.587 * pixels[:, :, 1]
        + 0.114 * pixels[:, :, 2]
    )

    normalized_gray = _normalise(gray)
    blurred = Image.fromarray((normalized_gray * 255).astype(np.uint8))
    low_frequency = np.asarray(
        blurred.resize(LOW_SIZE, Image.Resampling.BILINEAR), dtype=np.float32
    ).reshape(-1) / 255.0

    gradient_y, gradient_x = np.gradient(normalized_gray)
    edges = _normalise(np.hypot(gradient_x, gradient_y))
    edge_image = Image.fromarray((edges * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius=0.6)
    )
    edge_descriptor = np.asarray(
        edge_image.resize(EDGE_SIZE, Image.Resampling.BILINEAR), dtype=np.float32
    ).reshape(-1) / 255.0

    # Coarse RGB histograms add color/layout information without being overly
    # sensitive to the moving light overlay.
    color_histograms = []
    for channel in range(3):
        histogram, _ = np.histogram(pixels[:, :, channel], bins=8, range=(0, 1))
        color_histograms.append(histogram.astype(np.float32) / pixels[:, :, channel].size)

    return np.concatenate(
        (low_frequency, edge_descriptor, np.concatenate(color_histograms))
    )


def _distance(first: np.ndarray, second: np.ndarray) -> float:
    """Compare descriptors with structure weighted above coarse color."""

    low_end = LOW_LENGTH
    edge_end = LOW_LENGTH + EDGE_LENGTH
    low_distance = np.mean(np.abs(first[:low_end] - second[:low_end]))
    edge_distance = np.mean(np.abs(first[low_end:edge_end] - second[low_end:edge_end]))
    color_distance = np.mean(np.abs(first[edge_end:] - second[edge_end:]))
    return float(0.65 * low_distance + 0.25 * edge_distance + 0.10 * color_distance)


def _sample_descriptors(
    source: Path,
    sample_interval: float,
    analysis_width: int,
    max_duration: float | None,
) -> tuple[list[np.ndarray], float]:
    """Decode a low-resolution frame stream and return descriptors and duration."""

    if sample_interval <= 0:
        raise ValueError("sample interval must be greater than zero")
    if analysis_width < 32:
        raise ValueError("analysis width must be at least 32 pixels")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    filters = f"fps=1/{sample_interval:g},scale={analysis_width}:-2:flags=bilinear"
    frames = imageio_ffmpeg.read_frames(
        str(source),
        pix_fmt="rgb24",
        output_params=["-vf", filters],
    )
    metadata = next(frames)
    width, height = metadata["size"]
    duration = float(metadata.get("duration") or 0.0)
    if max_duration is not None:
        duration = min(duration, max_duration) if duration else max_duration

    descriptors: list[np.ndarray] = []
    expected_bytes = width * height * 3
    try:
        for raw_frame in frames:
            if max_duration is not None and len(descriptors) * sample_interval > max_duration:
                break
            if len(raw_frame) != expected_bytes:
                continue
            rgb = np.frombuffer(raw_frame, dtype=np.uint8).reshape((height, width, 3))
            descriptors.append(_descriptor(rgb))
    finally:
        frames.close()

    if not descriptors:
        raise RuntimeError(f"No video frames could be decoded from {source}")
    if not duration:
        duration = len(descriptors) * sample_interval
    return descriptors, duration


def _window_scores(
    descriptors: list[np.ndarray], sample_interval: float, window_seconds: float
) -> np.ndarray:
    """Compare the median descriptor before and after each candidate boundary."""

    half_window = max(2, math.ceil(window_seconds / sample_interval))
    scores = np.zeros(len(descriptors), dtype=np.float32)
    if len(descriptors) < (2 * half_window + 1):
        raise RuntimeError(
            "Video is too short for the configured analysis window; "
            "reduce --window-seconds or provide a longer video."
        )

    for center in range(half_window, len(descriptors) - half_window):
        before = np.median(descriptors[center - half_window : center], axis=0)
        after = np.median(descriptors[center : center + half_window], axis=0)
        scores[center] = _distance(before, after)
    return scores


def _choose_threshold(scores: np.ndarray, requested: float | None) -> float:
    if requested is not None:
        if requested <= 0:
            raise ValueError("--threshold must be greater than zero")
        return requested

    # Zero scores are meaningful: they are the normal no-change state. If we
    # excluded them, a video with only a few real boundaries would use the
    # boundary itself as its noise baseline and could set the threshold above
    # every genuine change.
    baseline = float(np.median(scores))
    mad = float(np.median(np.abs(scores - baseline)))
    # The floor prevents a very uniform video from becoming hypersensitive;
    # the robust statistic adapts to different source encodes and brightness.
    return max(0.10, baseline + 8.0 * max(mad, 0.0005))


def _candidate_boundaries(
    scores: np.ndarray,
    threshold: float,
    sample_interval: float,
    persist_samples: int,
    min_scene_duration: float,
) -> list[tuple[float, float]]:
    """Find persistent change runs and enforce a minimum scene duration."""

    if persist_samples < 1:
        raise ValueError("--persist-samples must be at least one")
    if min_scene_duration <= 0:
        raise ValueError("--min-scene-duration must be greater than zero")

    above = scores >= threshold
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, is_above in enumerate(above):
        if is_above and start is None:
            start = index
        elif not is_above and start is not None:
            if index - start >= persist_samples:
                runs.append((start, index - 1))
            start = None
    if start is not None and len(above) - start >= persist_samples:
        runs.append((start, len(above) - 1))

    candidates = []
    for start, end in runs:
        best_index = start + int(np.argmax(scores[start : end + 1]))
        candidates.append((start * sample_interval, float(scores[best_index])))

    selected: list[tuple[float, float]] = []
    for timestamp, score in candidates:
        if not selected or timestamp - selected[-1][0] >= min_scene_duration:
            selected.append((timestamp, score))
        elif score > selected[-1][1]:
            selected[-1] = (timestamp, score)
    return selected


def _extract_frame(source: Path, timestamp: float) -> Image.Image:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, timestamp):.3f}",
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-an",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-q:v",
        "2",
        "pipe:1",
    ]
    result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return Image.open(io.BytesIO(result.stdout)).convert("RGB")


def _select_representative_index(
    descriptors: list[np.ndarray],
    start: float,
    end: float,
    sample_interval: float,
    settle_seconds: float,
) -> tuple[int, float, np.ndarray]:
    first = max(start + settle_seconds, 0.0)
    last = max(first, end - min(2.0, max(0.5, sample_interval)))
    first_index = min(len(descriptors) - 1, max(0, math.ceil(first / sample_interval)))
    last_index = min(len(descriptors) - 1, max(first_index, math.floor(last / sample_interval)))
    indexes = list(range(first_index, last_index + 1))
    target = np.median(np.asarray([descriptors[index] for index in indexes]), axis=0)
    index = min(indexes, key=lambda candidate: _distance(descriptors[candidate], target))
    return index, index * sample_interval, target


def _format_timestamp(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _source_prefix(source: str) -> str:
    """Create a filesystem-safe origin prefix for generated image names."""

    if source.startswith(("http://", "https://")):
        parsed = urlparse(source)
        video_id = parse_qs(parsed.query).get("v", [""])[0]
        if not video_id and parsed.netloc.lower().endswith("youtu.be"):
            video_id = parsed.path.strip("/").split("/")[0]
        label = f"YT-{video_id}" if video_id else "YT-video"
    else:
        label = f"FILE-{Path(source).stem}"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-._")
    return safe[:96] or "VIDEO"


def _deduplicate_scenes(
    scenes: list[dict],
    scene_descriptors: list[np.ndarray],
    threshold: float,
    picture_prefix: str,
) -> list[dict]:
    """Assign stable IDs while retaining every scene occurrence."""

    if threshold <= 0:
        raise ValueError("--duplicate-threshold must be greater than zero")

    catalog: list[dict] = []
    for scene_index, (scene, descriptor) in enumerate(zip(scenes, scene_descriptors)):
        nearest_index = None
        nearest_distance = None
        if catalog:
            distances = [
                _distance(descriptor, picture["descriptor"]) for picture in catalog
            ]
            nearest_index = int(np.argmin(distances))
            nearest_distance = float(distances[nearest_index])

        if nearest_distance is not None and nearest_distance <= threshold:
            picture = catalog[nearest_index]
            scene["duplicate_distance"] = round(nearest_distance, 5)
        else:
            picture = {
                "picture_id": f"{picture_prefix}_{len(catalog) + 1:03d}",
                "descriptor": descriptor.copy(),
                "scene_indices": [],
            }
            catalog.append(picture)
            scene["duplicate_distance"] = None

        picture["scene_indices"].append(scene_index)
        scene["picture_id"] = picture["picture_id"]
        scene["unique_image"] = f"unique/{picture['picture_id']}.jpg"

    return catalog


def _write_contact_sheet(
    entries: list[dict], output_path: Path, image_root: Path, label_suffix: str = ""
) -> None:
    columns = 3
    cell_width, cell_height = 360, 240
    rows = max(1, math.ceil(len(entries) / columns))
    sheet = Image.new("RGB", (columns * cell_width, rows * cell_height), "#151515")
    draw = ImageDraw.Draw(sheet)

    for index, entry in enumerate(entries):
        image = Image.open(image_root / entry["image"]).convert("RGB")
        image.thumbnail((cell_width - 20, cell_height - 50), Image.Resampling.LANCZOS)
        x = (index % columns) * cell_width
        y = (index // columns) * cell_height
        paste_x = x + (cell_width - image.width) // 2
        paste_y = y + 8
        sheet.paste(image, (paste_x, paste_y))
        draw.text(
            (x + 10, y + cell_height - 32),
            f"{entry.get('picture_id', '')}  "
            f"{_format_timestamp(entry['representative_time'])}"
            f"{entry.get('label_suffix', label_suffix)}",
            fill="white",
        )
    sheet.save(output_path, quality=92)


def _prepare_cookie_file(cookie_file: Path) -> tuple[Path, Path | None]:
    """Return a yt-dlp cookie path and an optional temporary conversion path."""

    if cookie_file.suffix.lower() not in {".json", ".jsonl"}:
        return cookie_file, None

    try:
        data = json.loads(cookie_file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Cookie JSON is invalid: {error}") from error

    cookies = data.get("cookies") if isinstance(data, dict) else data
    if not isinstance(cookies, list):
        raise ValueError("Cookie JSON must contain a list or a 'cookies' list")

    temporary = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".txt", prefix="yt-cookies-", delete=False
    )
    temporary_path = Path(temporary.name)
    try:
        temporary.write("# Netscape HTTP Cookie File\n")
        for cookie in cookies:
            if not isinstance(cookie, dict) or not cookie.get("name"):
                continue
            name = str(cookie["name"])
            value = str(cookie.get("value", ""))
            domain = str(cookie.get("domain") or ".youtube.com")
            path = str(cookie.get("path") or "/")
            include_subdomains = "FALSE" if cookie.get("hostOnly") else "TRUE"
            secure = "TRUE" if cookie.get("secure", True) else "FALSE"
            expiration = cookie.get("expirationDate", cookie.get("expiration", 0)) or 0
            try:
                expiration = int(float(expiration))
            except (TypeError, ValueError):
                expiration = 0
            fields = [
                domain,
                include_subdomains,
                path,
                secure,
                str(expiration),
                name,
                value,
            ]
            if any("\t" in field or "\r" in field or "\n" in field for field in fields):
                continue
            temporary.write("\t".join(fields) + "\n")
        temporary.close()
    except Exception:
        temporary.close()
        temporary_path.unlink(missing_ok=True)
        raise
    return temporary_path, temporary_path


def _find_deno() -> Path | None:
    """Find Deno even when the user installed it outside the current PATH."""

    on_path = shutil.which("deno")
    if on_path:
        return Path(on_path)
    default_windows_path = Path.home() / ".deno" / "bin" / "deno.exe"
    return default_windows_path if default_windows_path.is_file() else None


def _download_url(
    url: str,
    download_dir: Path,
    height: int | None,
    label: str,
    cookies_from_browser: str | None = None,
    cookies_file: Path | None = None,
) -> Path:
    if cookies_from_browser and cookies_file:
        raise ValueError("Use either --cookies-from-browser or --cookies-file, not both")
    ytdlp = shutil.which("yt-dlp")
    if ytdlp:
        command = [ytdlp]
    else:
        try:
            import yt_dlp  # noqa: F401
        except ImportError as error:
            raise RuntimeError(
                "A YouTube URL was supplied, but yt-dlp is neither on PATH "
                "nor installed in the active Python environment"
            ) from error
        command = [sys.executable, "-m", "yt_dlp"]

    download_dir.mkdir(parents=True, exist_ok=True)
    template = download_dir / f"{label}.%(ext)s"
    format_selector = (
        f"bv*[height<={height}]/b[height<={height}]"
        if height is not None
        else "bv*/b"
    )
    command += [
        "--no-playlist",
        "--format",
        format_selector,
        "--output",
        str(template),
    ]
    deno = _find_deno()
    if deno:
        command += ["--js-runtimes", f"deno:{deno}"]
    if cookies_from_browser:
        command += ["--cookies-from-browser", cookies_from_browser]
    temporary_cookie_file = None
    if cookies_file:
        prepared_cookie_file, temporary_cookie_file = _prepare_cookie_file(cookies_file)
        command += ["--cookies", str(prepared_cookie_file)]
    command.append(url)
    try:
        subprocess.run(command, check=True)
    finally:
        if temporary_cookie_file:
            temporary_cookie_file.unlink(missing_ok=True)
    candidates = [
        path
        for path in download_dir.glob(f"{label}.*")
        if path.suffix.lower() not in {".json", ".jpg"}
    ]
    if not candidates:
        raise RuntimeError("yt-dlp completed but no downloaded video was found")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _resolve_source(
    source: str,
    download_dir: Path,
    height: int,
    cookies_from_browser: str | None = None,
    cookies_file: Path | None = None,
) -> Path:
    if source.startswith(("http://", "https://")):
        return _download_url(
            source,
            download_dir,
            height,
            label="source-analysis",
            cookies_from_browser=cookies_from_browser,
            cookies_file=cookies_file,
        )
    path = Path(source).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")
    return path.resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract one representative image for each persistent visual scene."
    )
    parser.add_argument("source", help="Local video path or YouTube URL")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output/pictures"),
        help="Directory for pictures, manifest, and contact sheet",
    )
    parser.add_argument(
        "--sample-interval",
        type=float,
        default=2.0,
        help="Seconds between analysis frames (default: 2)",
    )
    parser.add_argument(
        "--window-seconds",
        type=float,
        default=12.0,
        help="Seconds on each side of a candidate boundary (default: 12)",
    )
    parser.add_argument(
        "--min-scene-duration",
        type=float,
        default=30.0,
        help="Minimum distance between picture changes (default: 30)",
    )
    parser.add_argument(
        "--persist-samples",
        type=int,
        default=2,
        help="Consecutive high-scoring windows required (default: 2)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Manual visual-change threshold; omit for robust automatic threshold",
    )
    parser.add_argument(
        "--duplicate-threshold",
        type=float,
        default=0.08,
        help="Maximum descriptor distance for repeated pictures (default: 0.08)",
    )
    parser.add_argument(
        "--analysis-width",
        type=int,
        default=320,
        help="Width of the low-resolution analysis stream (default: 320)",
    )
    parser.add_argument(
        "--settle-seconds",
        type=float,
        default=6.0,
        help="Seconds after a boundary before selecting a picture (default: 6)",
    )
    parser.add_argument(
        "--download-height",
        type=int,
        default=360,
        help="Maximum height when source is a YouTube URL (default: 360)",
    )
    parser.add_argument(
        "--download-dir",
        type=Path,
        default=Path("work/downloads"),
        help="Directory for downloaded YouTube sources (default: work/downloads)",
    )
    parser.add_argument(
        "--final-height",
        type=int,
        default=None,
        help="Maximum final-download height; omit for the best available quality",
    )
    parser.add_argument(
        "--analysis-only",
        action="store_true",
        help="Keep the low-resolution analysis proxy for final images too",
    )
    parser.add_argument(
        "--cookies-from-browser",
        default=None,
        help="Browser name/profile for yt-dlp, e.g. chrome or edge:Default",
    )
    parser.add_argument(
        "--cookies-file",
        type=Path,
        default=None,
        help="Netscape cookies.txt or JSON cookie export",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=None,
        help="Optional analysis limit, useful for a quick test",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    # Windows consoles may still expose a legacy code page. Video filenames
    # from YouTube commonly contain Unicode punctuation or emoji.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        is_url = args.source.startswith(("http://", "https://"))
        analysis_source = _resolve_source(
            args.source,
            args.download_dir,
            args.download_height,
            args.cookies_from_browser,
            args.cookies_file,
        )
        print(
            f"Analyzing {analysis_source.name} at one frame every "
            f"{args.sample_interval:g}s..."
        )
        descriptors, duration = _sample_descriptors(
            analysis_source,
            args.sample_interval,
            args.analysis_width,
            args.max_duration,
        )
        if args.max_duration is not None:
            duration = min(duration, args.max_duration)
        scores = _window_scores(descriptors, args.sample_interval, args.window_seconds)
        threshold = _choose_threshold(scores, args.threshold)
        boundaries = _candidate_boundaries(
            scores,
            threshold,
            args.sample_interval,
            args.persist_samples,
            args.min_scene_duration,
        )
        # Do not create a tiny tail scene when a late flicker or transition is
        # detected close to the end of a file.
        boundaries = [
            boundary
            for boundary in boundaries
            if boundary[0] >= args.min_scene_duration
            and duration - boundary[0] >= args.min_scene_duration
        ]

        final_source = analysis_source
        if is_url and not args.analysis_only:
            print("Downloading the best available video stream for final images...")
            final_source = _download_url(
                args.source,
                args.download_dir,
                args.final_height,
                label="source-full",
                cookies_from_browser=args.cookies_from_browser,
                cookies_file=args.cookies_file,
            )

        picture_prefix = _source_prefix(args.source)
        starts = [0.0] + [timestamp for timestamp, _ in boundaries]
        occurrences_dir = output_dir / "occurrences"
        unique_dir = output_dir / "unique"
        occurrences_dir.mkdir(parents=True, exist_ok=True)
        unique_dir.mkdir(parents=True, exist_ok=True)
        scenes = []
        scene_descriptors = []
        for index, start in enumerate(starts):
            end = starts[index + 1] if index + 1 < len(starts) else duration
            if end - start < args.min_scene_duration and scenes:
                continue
            representative_index, representative_time, scene_descriptor = _select_representative_index(
                descriptors,
                start,
                end,
                args.sample_interval,
                args.settle_seconds,
            )
            image_name = f"{picture_prefix}_{len(scenes) + 1:03d}.jpg"
            _extract_frame(final_source, representative_time).save(
                occurrences_dir / image_name,
                format="JPEG",
                quality=95,
            )
            score = boundaries[index - 1][1] if index > 0 and index - 1 < len(boundaries) else None
            scenes.append(
                {
                    "scene_number": len(scenes) + 1,
                    "image": f"occurrences/{image_name}",
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "start_timestamp": _format_timestamp(start),
                    "end_timestamp": _format_timestamp(end),
                    "representative_time": round(representative_time, 3),
                    "representative_frame_index": representative_index,
                    "change_score": round(score, 5) if score is not None else None,
                }
            )
            scene_descriptors.append(scene_descriptor)

        catalog = _deduplicate_scenes(
            scenes, scene_descriptors, args.duplicate_threshold, picture_prefix
        )
        unique_pictures = []
        unique_sheet_entries = []
        for picture in catalog:
            first_scene = scenes[picture["scene_indices"][0]]
            unique_path = output_dir / first_scene["unique_image"]
            shutil.copyfile(output_dir / first_scene["image"], unique_path)
            occurrences = [
                {
                    "scene_number": scenes[scene_index]["scene_number"],
                    "start": scenes[scene_index]["start"],
                    "end": scenes[scene_index]["end"],
                    "representative_time": scenes[scene_index]["representative_time"],
                }
                for scene_index in picture["scene_indices"]
            ]
            unique_entry = {
                "picture_id": picture["picture_id"],
                "image": first_scene["unique_image"],
                "occurrence_count": len(occurrences),
                "first_seen": occurrences[0]["start"],
                "occurrences": occurrences,
            }
            unique_pictures.append(unique_entry)
            unique_sheet_entries.append(
                {
                    "picture_id": picture["picture_id"],
                    "image": first_scene["unique_image"],
                    "representative_time": first_scene["representative_time"],
                    "label_suffix": f"  ({len(occurrences)} occurrence(s))",
                }
            )

        manifest = {
            "source": args.source,
            "analysis_source": str(analysis_source),
            "final_source": str(final_source),
            "duration": round(duration, 3),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "parameters": {
                "sample_interval": args.sample_interval,
                "window_seconds_each_side": args.window_seconds,
                "min_scene_duration": args.min_scene_duration,
                "persist_samples": args.persist_samples,
                "analysis_width": args.analysis_width,
                "settle_seconds": args.settle_seconds,
                "threshold": round(threshold, 5),
                "threshold_mode": "manual" if args.threshold is not None else "automatic",
                "duplicate_threshold": args.duplicate_threshold,
                "name_prefix": picture_prefix,
                "analysis_height": args.download_height if is_url else None,
                "final_height": args.final_height,
                "analysis_only": args.analysis_only,
            },
            "scenes": scenes,
        }
        (output_dir / "scenes.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        unique_manifest = {
            "source": args.source,
            "analysis_source": str(analysis_source),
            "final_source": str(final_source),
            "created_at": manifest["created_at"],
            "name_prefix": picture_prefix,
            "duplicate_threshold": args.duplicate_threshold,
            "pictures": unique_pictures,
        }
        (output_dir / "unique_pictures.json").write_text(
            json.dumps(unique_manifest, indent=2), encoding="utf-8"
        )
        _write_contact_sheet(scenes, output_dir / "contact-sheet.jpg", output_dir)
        _write_contact_sheet(
            unique_sheet_entries,
            output_dir / "contact-sheet-unique.jpg",
            output_dir,
        )
        print(
            f"Detected {len(scenes)} scene occurrence(s), "
            f"{len(unique_pictures)} unique picture(s)."
        )
        print(f"Results: {output_dir}")
        print(f"Threshold: {threshold:.5f}")
        return 0
    except (FileNotFoundError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
