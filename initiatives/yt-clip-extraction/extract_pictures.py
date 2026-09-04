#!/usr/bin/env python3
"""Extract one canonical picture for every persistent visual scene.

The detector is deliberately conservative. It samples sparsely, compares
temporal medians rather than individual frames, and requires a scene change
to persist. This makes it suitable for videos whose still pictures contain a
repeating 5-6 second lighting animation. Canonical pictures are composited
from multiple settled source frames by default to suppress bright overlays.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import stat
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

from edge_cookie_client import create_cookie_file, erase_cookie_file


LOW_SIZE = (32, 18)
EDGE_SIZE = (32, 18)
LOW_LENGTH = LOW_SIZE[0] * LOW_SIZE[1]
EDGE_LENGTH = EDGE_SIZE[0] * EDGE_SIZE[1]
DEFAULT_COMPOSITE_FRAMES = 9
DEFAULT_COMPOSITE_WINDOW_SECONDS = 6.0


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
        candidates.append((best_index * sample_interval, float(scores[best_index])))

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


def _scene_frame_indexes(
    start: float,
    end: float,
    sample_interval: float,
    settle_seconds: float,
    frame_count: int,
    descriptor_count: int,
) -> list[int]:
    """Choose evenly spaced settled analysis-frame indexes for a scene."""

    if frame_count < 1:
        raise ValueError("frame count must be at least one")
    if descriptor_count < 1:
        raise ValueError("descriptor count must be at least one")

    first = max(start + settle_seconds, 0.0)
    last = max(first, end - min(2.0, max(0.5, sample_interval)))
    first_index = min(
        descriptor_count - 1, max(0, math.ceil(first / sample_interval))
    )
    last_index = min(
        descriptor_count - 1,
        max(first_index, math.floor(last / sample_interval)),
    )
    available = last_index - first_index + 1
    count = min(frame_count, available)
    indexes = np.linspace(first_index, last_index, num=count, dtype=int)
    return sorted(set(int(index) for index in indexes))


def _composite_frame_times(
    start: float,
    end: float,
    settle_seconds: float,
    window_seconds: float,
    frame_count: int,
) -> list[float]:
    """Choose evenly spaced source-frame times from a settled scene window."""

    if window_seconds <= 0:
        raise ValueError("composite window must be greater than zero")
    if frame_count < 1:
        raise ValueError("frame count must be at least one")

    first = max(start + settle_seconds, 0.0)
    last = max(first, end - 2.0)
    last = min(last, first + window_seconds)
    if last <= first:
        return [first]
    return [
        float(timestamp)
        for timestamp in np.linspace(first, last, num=frame_count)
    ]


def _select_representative_index(
    descriptors: list[np.ndarray],
    start: float,
    end: float,
    sample_interval: float,
    settle_seconds: float,
) -> tuple[int, float, np.ndarray]:
    indexes = _scene_frame_indexes(
        start,
        end,
        sample_interval,
        settle_seconds,
        frame_count=len(descriptors),
        descriptor_count=len(descriptors),
    )
    target = np.median(np.asarray([descriptors[index] for index in indexes]), axis=0)
    index = min(indexes, key=lambda candidate: _distance(descriptors[candidate], target))
    return index, index * sample_interval, target


def _darkest_pixel_composite(images: Iterable[Image.Image]) -> Image.Image:
    """Build an image from the darkest RGB value observed at each pixel."""

    frames = list(images)
    if not frames:
        raise ValueError("at least one image is required")

    composite = np.asarray(frames[0].convert("RGB"), dtype=np.uint8).copy()
    for frame in frames[1:]:
        pixels = np.asarray(frame.convert("RGB"), dtype=np.uint8)
        if pixels.shape != composite.shape:
            raise ValueError("all composite images must have the same dimensions")
        np.minimum(composite, pixels, out=composite)
    return Image.fromarray(composite, mode="RGB")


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
    """Cluster duplicate scenes and assign deterministic IDs.

    Duplicate relationships are treated as an undirected graph. Connected
    components make the grouping independent of input traversal order, while
    a medoid provides a representative occurrence for each component.
    """

    if threshold <= 0:
        raise ValueError("--duplicate-threshold must be greater than zero")

    if len(scenes) != len(scene_descriptors):
        raise ValueError("Each scene must have exactly one descriptor")

    count = len(scene_descriptors)
    distances = np.zeros((count, count), dtype=np.float32)
    adjacency = [set() for _ in range(count)]
    for first in range(count):
        for second in range(first + 1, count):
            distance = _distance(scene_descriptors[first], scene_descriptors[second])
            distances[first, second] = distances[second, first] = distance
            if distance <= threshold:
                adjacency[first].add(second)
                adjacency[second].add(first)

    components: list[list[int]] = []
    remaining = set(range(count))
    while remaining:
        seed = min(remaining)
        stack = [seed]
        component = []
        remaining.remove(seed)
        while stack:
            current = stack.pop()
            component.append(current)
            neighbors = sorted(adjacency[current] & remaining, reverse=True)
            for neighbor in neighbors:
                remaining.remove(neighbor)
                stack.append(neighbor)
        components.append(sorted(component))

    catalog: list[dict] = []
    for component in sorted(components, key=lambda indexes: indexes[0]):
        medoid_index = min(
            component,
            key=lambda candidate: (
                float(np.sum(distances[candidate, component])),
                candidate,
            ),
        )
        picture_id = f"{picture_prefix}_{len(catalog) + 1:03d}"
        for scene_index in component:
            distance = float(distances[scene_index, medoid_index])
            scenes[scene_index]["duplicate_distance"] = (
                None if scene_index == medoid_index else round(distance, 5)
            )
            scenes[scene_index]["picture_id"] = picture_id
            scenes[scene_index]["unique_image"] = f"{picture_id}.jpg"
        catalog.append(
            {
                "picture_id": picture_id,
                "descriptor": scene_descriptors[medoid_index].copy(),
                "scene_indices": component,
                "representative_scene_index": medoid_index,
            }
        )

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


def _download_label(source: str, purpose: str, height: int | None) -> str:
    """Return a cache label that includes all format-affecting settings."""

    quality = f"h{height}" if height is not None else "best"
    return f"{_source_prefix(source)}_{purpose}-{quality}"


def _download_attempts(height: int | None) -> list[tuple[str, str]]:
    """Return isolated download strategies in preferred fallback order."""

    limit = f"[height<={height}]" if height is not None else ""
    h264 = ("h264", f"bv{limit}[vcodec^=avc1]")
    combined = ("combined", f"b{limit}")
    vp9 = ("vp9", f"bv{limit}[vcodec^=vp]")
    any_codec = ("any", f"bv{limit}/b{limit}")
    if height is None:
        # Preserve final-image resolution: combined streams are commonly capped
        # at 360p even when high-resolution video-only streams are available.
        return [h264, vp9, any_codec, combined]
    return [h264, combined, vp9, any_codec]


def _completed_downloads(download_dir: Path, label: str) -> list[Path]:
    """Find only completed media files for a cache label."""

    media_suffixes = {
        ".mp4",
        ".webm",
        ".mkv",
        ".mov",
        ".m4v",
        ".avi",
        ".flv",
        ".3gp",
        ".ts",
    }
    return [
        path
        for path in download_dir.glob(f"{label}.*")
        if path.is_file()
        and path.suffix.lower() in media_suffixes
    ]


def _validate_download(path: Path) -> None:
    """Reject empty, partial, or non-decodable download results."""

    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError(f"Downloaded file is missing or unexpectedly small: {path}")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-xerror",
        "-abort_on",
        "empty_output",
        "-sseof",
        "-3",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-frames:v",
        "1",
        "-f",
        "null",
        "-",
    ]
    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=60,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Downloaded video failed validation: {path}") from error


def _download_url(
    url: str,
    download_dir: Path,
    height: int | None,
    label: str,
    cookies_from_browser: str | None = None,
    cookies_file: Path | None = None,
    attempt_timeout: float = 1800.0,
    youtube_player_client: str | None = None,
    http_chunk_size: str | None = None,
) -> Path:
    if cookies_from_browser and cookies_file:
        raise ValueError("Use either --cookies-from-browser or --cookies-file, not both")

    download_dir.mkdir(parents=True, exist_ok=True)
    attempts = _download_attempts(height)
    failures = []

    # Cache resolution is a separate phase. A valid lower-priority fallback
    # must prevent a speculative network attempt for an absent preferred codec.
    for strategy, _ in attempts:
        attempt_label = f"{label}-{strategy}"
        candidates = _completed_downloads(download_dir, attempt_label)
        for candidate in sorted(
            candidates, key=lambda path: path.stat().st_mtime, reverse=True
        ):
            try:
                _validate_download(candidate)
                print(f"Using cached {strategy} download: {candidate.name}")
                return candidate
            except RuntimeError as error:
                failures.append(str(error))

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

    common_command = command + [
        "--no-playlist",
        "--newline",
        "--no-continue",
        "--force-overwrites",
        "--socket-timeout",
        "30",
        "--retries",
        "5",
        "--fragment-retries",
        "5",
        "--retry-sleep",
        "http:exp=1:8",
    ]
    deno = _find_deno()
    if deno:
        common_command += ["--js-runtimes", f"deno:{deno}"]
    if youtube_player_client:
        common_command += [
            "--extractor-args",
            f"youtube:player_client={youtube_player_client}",
        ]
    if http_chunk_size:
        common_command += ["--http-chunk-size", http_chunk_size]
    if cookies_from_browser:
        common_command += ["--cookies-from-browser", cookies_from_browser]
    temporary_cookie_file = None
    if cookies_file:
        prepared_cookie_file, temporary_cookie_file = _prepare_cookie_file(cookies_file)
        common_command += ["--cookies", str(prepared_cookie_file)]

    try:
        for strategy, format_selector in attempts:
            attempt_label = f"{label}-{strategy}"
            template = download_dir / f"{attempt_label}.%(ext)s"
            log_path = download_dir / f"{attempt_label}.download.log"
            attempt_command = common_command + [
                "--format",
                format_selector,
                "--output",
                str(template),
                url,
            ]
            print(
                f"Downloading with {strategy} strategy "
                f"(timeout {attempt_timeout:g}s); log: {log_path}"
            )
            try:
                with log_path.open("a", encoding="utf-8", errors="replace") as log:
                    log.write(f"\n=== strategy={strategy} format={format_selector} ===\n")
                    subprocess.run(
                        attempt_command,
                        check=True,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=attempt_timeout,
                    )
            except subprocess.TimeoutExpired:
                failures.append(f"{strategy}: timed out after {attempt_timeout:g}s")
                continue
            except subprocess.CalledProcessError as error:
                failures.append(f"{strategy}: yt-dlp exited with status {error.returncode}")
                continue

            candidates = _completed_downloads(download_dir, attempt_label)
            if not candidates:
                failures.append(f"{strategy}: yt-dlp produced no completed media file")
                continue
            candidate = max(candidates, key=lambda path: path.stat().st_mtime)
            try:
                _validate_download(candidate)
                return candidate
            except RuntimeError as error:
                failures.append(str(error))
    finally:
        if temporary_cookie_file:
            temporary_cookie_file.unlink(missing_ok=True)
    details = "; ".join(failures) if failures else "no strategy was attempted"
    raise RuntimeError(f"All YouTube download strategies failed: {details}")


def _resolve_source(
    source: str,
    download_dir: Path,
    height: int,
    cookies_from_browser: str | None = None,
    cookies_file: Path | None = None,
    attempt_timeout: float = 1800.0,
    youtube_player_client: str | None = None,
    http_chunk_size: str | None = None,
) -> Path:
    if source.startswith(("http://", "https://")):
        return _download_url(
            source,
            download_dir,
            height,
            label=_download_label(source, "analysis", height),
            cookies_from_browser=cookies_from_browser,
            cookies_file=cookies_file,
            attempt_timeout=attempt_timeout,
            youtube_player_client=youtube_player_client,
            http_chunk_size=http_chunk_size,
        )
    path = Path(source).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")
    return path.resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract one canonical image for each persistent visual scene."
    )
    parser.add_argument("source", help="Local video path or YouTube URL")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output/unique-pictures"),
        help="Directory for canonical pictures and their catalog",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=Path("work"),
        help="Directory for occurrence images and analysis artifacts (default: work)",
    )
    parser.add_argument(
        "--completed-list",
        type=Path,
        default=Path("output/completed-pictures.txt"),
        help="Completed YouTube picture IDs (default: output/completed-pictures.txt)",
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
        "--composite-frames",
        type=int,
        default=DEFAULT_COMPOSITE_FRAMES,
        help=(
            "Number of settled HQ frames to combine using darkest pixels "
            f"(default: {DEFAULT_COMPOSITE_FRAMES})"
        ),
    )
    parser.add_argument(
        "--composite-window-seconds",
        type=float,
        default=DEFAULT_COMPOSITE_WINDOW_SECONDS,
        help=(
            "Length of the settled source window used for darkest-pixel "
            f"compositing (default: {DEFAULT_COMPOSITE_WINDOW_SECONDS:g})"
        ),
    )
    parser.add_argument(
        "--original-frame",
        action="store_true",
        help="Use the original single representative HQ frame instead of compositing",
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
        default=Path("work/edge-downloads"),
        help="Directory for authenticated YouTube downloads (default: work/edge-downloads)",
    )
    parser.add_argument(
        "--download-attempt-timeout",
        type=float,
        default=1800.0,
        help="Maximum seconds for each codec download strategy (default: 1800)",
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
        "--bridge-timeout",
        type=float,
        default=20.0,
        help="Seconds to wait for cookies from the live Edge session (default: 20)",
    )
    parser.add_argument(
        "--youtube-player-client",
        default=None,
        help="Optional yt-dlp YouTube player client, e.g. mweb",
    )
    parser.add_argument(
        "--http-chunk-size",
        default=None,
        help="Optional yt-dlp HTTP chunk size, e.g. 10M",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=None,
        help="Optional analysis limit, useful for a quick test",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run even when this YouTube video is already marked complete",
    )
    return parser


def _validate_args(args: argparse.Namespace) -> None:
    """Reject invalid numeric combinations before downloads or output writes."""

    positive_values = {
        "--sample-interval": args.sample_interval,
        "--window-seconds": args.window_seconds,
        "--min-scene-duration": args.min_scene_duration,
        "--duplicate-threshold": args.duplicate_threshold,
        "--download-height": args.download_height,
        "--download-attempt-timeout": args.download_attempt_timeout,
        "--bridge-timeout": args.bridge_timeout,
    }
    for option, value in positive_values.items():
        if value <= 0:
            raise ValueError(f"{option} must be greater than zero")
    if args.persist_samples < 1:
        raise ValueError("--persist-samples must be at least one")
    if args.threshold is not None and args.threshold <= 0:
        raise ValueError("--threshold must be greater than zero")
    if args.analysis_width < 32:
        raise ValueError("--analysis-width must be at least 32 pixels")
    if args.settle_seconds < 0:
        raise ValueError("--settle-seconds must be zero or greater")
    if args.composite_frames < 2:
        raise ValueError("--composite-frames must be at least two")
    if args.composite_window_seconds <= 0:
        raise ValueError("--composite-window-seconds must be greater than zero")
    if args.final_height is not None and args.final_height <= 0:
        raise ValueError("--final-height must be greater than zero")
    if args.max_duration is not None and args.max_duration <= 0:
        raise ValueError("--max-duration must be greater than zero")
    if args.http_chunk_size is not None and not re.fullmatch(
        r"[1-9]\d*(?:\.\d+)?[KMG]?", args.http_chunk_size, re.IGNORECASE
    ):
        raise ValueError("--http-chunk-size must be a positive size, e.g. 10M")


def _youtube_video_id(source: str) -> str | None:
    if not source.startswith(("http://", "https://")):
        return None
    parsed = urlparse(source)
    video_id = parse_qs(parsed.query).get("v", [""])[0]
    if not video_id and parsed.netloc.lower().endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]
    return video_id or None


def _edge_cookie_url(source: str) -> str:
    """Normalize supported short links to the HTTPS host allowed by the bridge."""

    parsed = urlparse(source)
    if parsed.scheme == "https" and parsed.netloc.lower().endswith("youtu.be"):
        video_id = _youtube_video_id(source)
        if video_id:
            return f"https://www.youtube.com/watch?v={video_id}"
    return source


def _completed_video_sequence(completion_file: Path) -> list[str]:
    if not completion_file.is_file():
        return []
    return [
        line.strip()
        for line in completion_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def _completed_video_ids(completion_file: Path) -> set[str]:
    return set(_completed_video_sequence(completion_file))


def _mark_video_completed(video_id: str, completion_file: Path) -> None:
    completed = _completed_video_ids(completion_file)
    if video_id in completed:
        return
    completion_file.parent.mkdir(parents=True, exist_ok=True)
    with completion_file.open("a", encoding="utf-8", newline="\n") as stream:
        if completion_file.stat().st_size and not completion_file.read_bytes().endswith(
            (b"\n", b"\r")
        ):
            stream.write("\n")
        stream.write(video_id + "\n")


def _clear_directory(root: Path, preserve_names: set[str] | None = None) -> None:
    """Remove a directory's children without renaming the directory itself."""

    preserve_names = preserve_names or set()
    _make_tree_writable(root)
    for child in root.iterdir():
        if child.name in preserve_names:
            continue
        if child.is_dir():
            _remove_tree(child)
        else:
            child.chmod(stat.S_IWRITE)
            child.unlink()


def _make_tree_writable(root: Path) -> None:
    """Clear Windows read-only attributes that OneDrive applies to directories."""

    if not root.exists():
        return
    for path in root.rglob("*"):
        try:
            path.chmod(stat.S_IWRITE)
        except OSError:
            pass
    root.chmod(stat.S_IWRITE)


def _remove_tree(root: Path) -> None:
    if root.exists():
        _make_tree_writable(root)
        shutil.rmtree(root)


def _current_video_id(current_file: Path, completion_file: Path) -> str | None:
    """Read the active video, falling back to the most recent completion."""

    if current_file.is_file():
        current = current_file.read_text(encoding="utf-8").strip()
        if current:
            return current
    completed = _completed_video_sequence(completion_file)
    return completed[-1] if completed else None


def _sequential_action(
    requested_video_id: str, current_video_id: str | None, completed_video_ids: set[str]
) -> str:
    """Return initialize/reuse/advance, refusing to abandon unfinished work."""

    if current_video_id is None:
        return "initialize"
    if requested_video_id == current_video_id:
        return "reuse"
    if current_video_id not in completed_video_ids:
        raise RuntimeError(
            f"YouTube video {current_video_id} is still active and incomplete; "
            "finish it before starting another video."
        )
    return "advance"


def _set_current_video_id(video_id: str, current_file: Path) -> None:
    current_file.parent.mkdir(parents=True, exist_ok=True)
    current_file.write_text(video_id + "\n", encoding="utf-8")


def _clear_download_cache(download_dir: Path) -> None:
    """Remove generated cache contents while retaining its discovery marker."""

    if not download_dir.exists():
        return
    if not download_dir.is_dir():
        raise ValueError(f"Download cache path is not a directory: {download_dir}")
    _make_tree_writable(download_dir)
    for child in download_dir.iterdir():
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            _remove_tree(child)
        else:
            child.chmod(stat.S_IWRITE)
            child.unlink()


def main(argv: Iterable[str] | None = None) -> int:
    # Windows consoles may still expose a legacy code page. Video filenames
    # from YouTube commonly contain Unicode punctuation or emoji.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    output_dir = args.output_dir.resolve()
    work_dir = args.work_dir.resolve()
    completion_file = args.completed_list.resolve()
    current_file = work_dir / "current-video.txt"
    edge_cookie_path: Path | None = None

    try:
        _validate_args(args)
        if output_dir.exists() and not output_dir.is_dir():
            raise ValueError(f"Output path is not a directory: {output_dir}")
        video_id = _youtube_video_id(args.source)
        completed_video_ids = _completed_video_ids(completion_file)
        if (
            video_id is not None
            and args.max_duration is None
            and not args.force
            and video_id in completed_video_ids
        ):
            print(f"Already completed YouTube video {video_id}; stopping.")
            print("Use --force to run it again.")
            return 0
        if video_id is not None:
            sequential_action = _sequential_action(
                video_id,
                _current_video_id(current_file, completion_file),
                completed_video_ids,
            )
            if sequential_action == "advance":
                download_cache = args.download_dir.resolve()
                _clear_download_cache(download_cache)
                print(f"Cleared download cache before new video: {download_cache}")
            if sequential_action != "reuse":
                _set_current_video_id(video_id, current_file)
        is_url = args.source.startswith(("http://", "https://"))
        if is_url:
            edge_cookie_path = create_cookie_file(
                _edge_cookie_url(args.source), args.bridge_timeout
            )
            print("Received live YouTube cookies from Edge for this run.")
        youtube_player_client = args.youtube_player_client or ("mweb" if is_url else None)
        http_chunk_size = args.http_chunk_size or ("10M" if is_url else None)
        picture_prefix = _source_prefix(args.source)
        analysis_source = _resolve_source(
            args.source,
            args.download_dir,
            args.download_height,
            None,
            edge_cookie_path,
            args.download_attempt_timeout,
            youtube_player_client,
            http_chunk_size,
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
                label=_download_label(args.source, "full", args.final_height),
                cookies_file=edge_cookie_path,
                attempt_timeout=args.download_attempt_timeout,
                youtube_player_client=youtube_player_client,
                http_chunk_size=http_chunk_size,
            )

        work_dir.mkdir(parents=True, exist_ok=True)
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        preserved_output = {".gitkeep"}
        preserved_output.update(path.name for path in output_dir.glob("*.jpg"))
        _clear_directory(output_dir, preserve_names=preserved_output)

        starts = [0.0] + [timestamp for timestamp, _ in boundaries]
        occurrences_dir = work_dir / "occurrences"
        if occurrences_dir.exists():
            _clear_directory(occurrences_dir, preserve_names={".gitkeep"})
        occurrences_dir.mkdir(parents=True, exist_ok=True)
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
            occurrence_path = occurrences_dir / image_name
            if args.original_frame:
                representative_image = _extract_frame(final_source, representative_time)
                try:
                    representative_image.save(
                        occurrence_path,
                        format="JPEG",
                        quality=95,
                    )
                finally:
                    representative_image.close()
                source_frame_count = 1
            else:
                composite_times = _composite_frame_times(
                    start,
                    end,
                    args.settle_seconds,
                    args.composite_window_seconds,
                    args.composite_frames,
                )
                composite_images = [
                    _extract_frame(final_source, timestamp)
                    for timestamp in composite_times
                ]
                try:
                    composite_image = _darkest_pixel_composite(composite_images)
                    composite_image.save(
                        occurrence_path,
                        format="JPEG",
                        quality=95,
                    )
                    composite_image.close()
                finally:
                    for frame in composite_images:
                        frame.close()
                source_frame_count = len(composite_images)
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
                    "source_frame_count": source_frame_count,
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
            representative_scene = scenes[picture["representative_scene_index"]]
            unique_path = output_dir / representative_scene["unique_image"]
            shutil.copyfile(work_dir / representative_scene["image"], unique_path)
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
                "image": representative_scene["unique_image"],
                "occurrence_count": len(occurrences),
                "first_seen": occurrences[0]["start"],
                "representative_scene_number": representative_scene["scene_number"],
                "occurrences": occurrences,
            }
            unique_pictures.append(unique_entry)
            unique_sheet_entries.append(
                {
                    "picture_id": picture["picture_id"],
                    "image": representative_scene["unique_image"],
                    "representative_time": representative_scene["representative_time"],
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
                "download_attempt_timeout": (
                    args.download_attempt_timeout if is_url else None
                ),
                "final_height": args.final_height,
                "analysis_only": args.analysis_only,
                "picture_mode": "original" if args.original_frame else "darkest-pixel",
                "composite_frames": (
                    None if args.original_frame else args.composite_frames
                ),
                "composite_window_seconds": (
                    None
                    if args.original_frame
                    else args.composite_window_seconds
                ),
            },
            "scenes": scenes,
        }
        (work_dir / "scenes.json").write_text(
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
        (work_dir / "unique_pictures.json").write_text(
            json.dumps(unique_manifest, indent=2), encoding="utf-8"
        )
        _write_contact_sheet(
            scenes, work_dir / "contact-sheet-occurrences.jpg", work_dir
        )
        _write_contact_sheet(
            unique_sheet_entries,
            work_dir / "contact-sheet.jpg",
            output_dir,
        )
        if (
            video_id is not None
            and args.max_duration is None
            and not args.analysis_only
        ):
            _mark_video_completed(video_id, completion_file)
        print(
            f"Detected {len(scenes)} scene occurrence(s), "
            f"{len(unique_pictures)} unique picture(s)."
        )
        print(f"Results: {output_dir}")
        print(f"Threshold: {threshold:.5f}")
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    finally:
        erase_cookie_file(edge_cookie_path)


if __name__ == "__main__":
    raise SystemExit(main())
