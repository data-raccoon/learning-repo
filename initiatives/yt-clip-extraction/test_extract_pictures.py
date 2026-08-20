"""Regression tests for the picture-extraction pipeline."""

from __future__ import annotations

import importlib.util
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np


MODULE_PATH = Path(__file__).with_name("extract_pictures.py")
SPEC = importlib.util.spec_from_file_location("extract_pictures", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
extract_pictures = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(extract_pictures)


def descriptor(value: float) -> np.ndarray:
    length = extract_pictures.LOW_LENGTH + extract_pictures.EDGE_LENGTH + 24
    return np.full(length, value, dtype=np.float32)


class BoundaryTests(unittest.TestCase):
    def test_boundary_uses_peak_timestamp_not_start_of_run(self) -> None:
        scores = np.array([0.0, 0.11, 0.20, 0.15, 0.0], dtype=np.float32)

        boundaries = extract_pictures._candidate_boundaries(
            scores,
            threshold=0.10,
            sample_interval=2.0,
            persist_samples=2,
            min_scene_duration=1.0,
        )

        self.assertEqual(len(boundaries), 1)
        self.assertEqual(boundaries[0][0], 4.0)
        self.assertAlmostEqual(boundaries[0][1], 0.20, places=6)


class DeduplicationTests(unittest.TestCase):
    def test_connected_duplicates_use_medoid_as_representative(self) -> None:
        scenes = [{}, {}, {}, {}]
        descriptors = [
            descriptor(0.00),
            descriptor(0.04),
            descriptor(0.08),
            descriptor(0.30),
        ]

        catalog = extract_pictures._deduplicate_scenes(
            scenes, descriptors, threshold=0.05, picture_prefix="TEST"
        )

        self.assertEqual([entry["scene_indices"] for entry in catalog], [[0, 1, 2], [3]])
        self.assertEqual(catalog[0]["representative_scene_index"], 1)
        self.assertEqual([scene["picture_id"] for scene in scenes], [
            "TEST_001",
            "TEST_001",
            "TEST_001",
            "TEST_002",
        ])
        self.assertIsNone(scenes[1]["duplicate_distance"])
        self.assertAlmostEqual(scenes[0]["duplicate_distance"], 0.04, places=5)

    def test_scene_and_descriptor_counts_must_match(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly one descriptor"):
            extract_pictures._deduplicate_scenes([{}], [], 0.05, "TEST")


class DownloadCacheTests(unittest.TestCase):
    def test_download_label_includes_purpose_and_quality(self) -> None:
        source = "https://www.youtube.com/watch?v=abc123"

        self.assertEqual(
            extract_pictures._download_label(source, "analysis", 360),
            "YT-abc123_analysis-h360",
        )
        self.assertEqual(
            extract_pictures._download_label(source, "full", None),
            "YT-abc123_full-best",
        )
        self.assertNotEqual(
            extract_pictures._download_label(source, "analysis", 360),
            extract_pictures._download_label(source, "analysis", 720),
        )

    def test_download_strategies_are_isolated_and_ordered(self) -> None:
        attempts = extract_pictures._download_attempts(360)

        self.assertEqual(
            [name for name, _ in attempts], ["h264", "combined", "vp9", "any"]
        )
        self.assertIn("height<=360", attempts[0][1])
        self.assertIn("vcodec^=avc1", attempts[0][1])
        self.assertEqual(attempts[-1][1], "bv[height<=360]/b[height<=360]")

        full_attempts = extract_pictures._download_attempts(None)
        self.assertEqual(
            [name for name, _ in full_attempts], ["h264", "vp9", "any", "combined"]
        )

    def test_completed_downloads_exclude_partial_and_diagnostic_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            completed = root / "video-h264.mp4"
            completed.write_bytes(b"complete")
            (root / "video-h264.mp4.part").write_bytes(b"partial")
            (root / "video-h264.download.log").write_text("log", encoding="utf-8")
            (root / "video-h264.info.json").write_text("{}", encoding="utf-8")

            self.assertEqual(
                extract_pictures._completed_downloads(root, "video-h264"),
                [completed],
            )

    def test_validation_rejects_a_nonvideo_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            invalid = Path(temporary) / "invalid.mp4"
            invalid.write_bytes(b"not a video" * 200)

            with self.assertRaisesRegex(RuntimeError, "failed validation"):
                extract_pictures._validate_download(invalid)

    def test_compatible_fallback_cache_prevents_all_network_attempts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cached = root / "YT-abc123_full-best-vp9.webm"
            cached.write_bytes(b"x" * 2048)

            with mock.patch.object(extract_pictures, "_validate_download"), \
                 mock.patch.object(extract_pictures.shutil, "which") as find_ytdlp, \
                 mock.patch.object(extract_pictures.subprocess, "run") as run:
                result = extract_pictures._download_url(
                    "https://youtu.be/abc123", root, None, "YT-abc123_full-best"
                )

            self.assertEqual(result, cached)
            find_ytdlp.assert_not_called()
            run.assert_not_called()

    def test_download_falls_back_without_reusing_the_failed_cache_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = []

            def run(command, **kwargs):
                commands.append(command)
                if len(commands) == 1:
                    raise subprocess.CalledProcessError(1, command)
                template = Path(command[command.index("--output") + 1])
                Path(str(template).replace("%(ext)s", "mp4")).write_bytes(b"x" * 2048)
                return subprocess.CompletedProcess(command, 0)

            with mock.patch.object(extract_pictures.shutil, "which", return_value="yt-dlp"), \
                 mock.patch.object(extract_pictures, "_find_deno", return_value=None), \
                 mock.patch.object(extract_pictures, "_validate_download"), \
                 mock.patch.object(extract_pictures.subprocess, "run", side_effect=run):
                result = extract_pictures._download_url(
                    "https://youtu.be/abc123", root, 360, "YT-abc123_analysis-h360"
                )

            self.assertEqual(result.name, "YT-abc123_analysis-h360-combined.mp4")
            self.assertIn("YT-abc123_analysis-h360-h264", " ".join(commands[0]))
            self.assertIn("YT-abc123_analysis-h360-combined", " ".join(commands[1]))
            self.assertIn("--no-continue", commands[0])
            self.assertIn("--force-overwrites", commands[0])

    def test_download_passes_authenticated_transport_options(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = []

            def run(command, **kwargs):
                commands.append(command)
                template = Path(command[command.index("--output") + 1])
                Path(str(template).replace("%(ext)s", "mp4")).write_bytes(b"x" * 2048)
                return subprocess.CompletedProcess(command, 0)

            with mock.patch.object(extract_pictures.shutil, "which", return_value="yt-dlp"), \
                 mock.patch.object(extract_pictures, "_find_deno", return_value=None), \
                 mock.patch.object(extract_pictures, "_validate_download"), \
                 mock.patch.object(extract_pictures.subprocess, "run", side_effect=run):
                extract_pictures._download_url(
                    "https://youtu.be/abc123",
                    root,
                    360,
                    "YT-abc123_analysis-h360",
                    youtube_player_client="mweb",
                    http_chunk_size="10M",
                )

            self.assertIn("youtube:player_client=mweb", commands[0])
            self.assertIn("--http-chunk-size", commands[0])
            self.assertIn("10M", commands[0])


class OutputPublishingTests(unittest.TestCase):
    def test_publish_replaces_complete_old_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "pictures"
            staging = root / ".pictures.staging-test"
            output.mkdir()
            staging.mkdir()
            (output / "stale.jpg").write_bytes(b"old")
            (staging / "scenes.json").write_text("{}", encoding="utf-8")
            if os.name == "nt":
                output.chmod(stat.S_IREAD)
                staging.chmod(stat.S_IREAD)

            extract_pictures._publish_output(staging, output)

            self.assertFalse((output / "stale.jpg").exists())
            self.assertEqual((output / "scenes.json").read_text(encoding="utf-8"), "{}")
            self.assertFalse(staging.exists())
            self.assertEqual(list(root.glob(".pictures.backup-*")), [])

    def test_in_place_publish_replaces_old_output_and_removes_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "pictures"
            staging = root / ".pictures.staging-test"
            backup = root / ".pictures.backup-test"
            output.mkdir()
            staging.mkdir()
            (output / "stale.jpg").write_bytes(b"old")
            (output / "unique").mkdir()
            (output / "unique" / "YT-old_001.jpg").write_bytes(b"unique-old")
            (staging / "unique").mkdir()
            (staging / "unique" / "YT-new_001.jpg").write_bytes(b"unique-new")
            (staging / "scenes.json").write_text("{}", encoding="utf-8")

            extract_pictures._publish_output_in_place(staging, output, backup)

            self.assertFalse((output / "stale.jpg").exists())
            self.assertEqual((output / "scenes.json").read_text(encoding="utf-8"), "{}")
            self.assertEqual(
                (output / "unique" / "YT-old_001.jpg").read_bytes(), b"unique-old"
            )
            self.assertEqual(
                (output / "unique" / "YT-new_001.jpg").read_bytes(), b"unique-new"
            )
            self.assertFalse(staging.exists())
            self.assertFalse(backup.exists())

    def test_successful_unique_images_are_seeded_into_staging(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "pictures"
            staging = root / ".pictures.staging-test"
            (output / "unique").mkdir(parents=True)
            staging.mkdir()
            (output / "unique" / "YT-old_001.jpg").write_bytes(b"old")

            extract_pictures._seed_successful_unique(staging, output)

            self.assertEqual(
                (staging / "unique" / "YT-old_001.jpg").read_bytes(), b"old"
            )


class SequentialWorkflowTests(unittest.TestCase):
    def test_sequential_action_advances_only_after_success(self) -> None:
        completed = {"old-video"}

        self.assertEqual(
            extract_pictures._sequential_action("new-video", "old-video", completed),
            "advance",
        )
        self.assertEqual(
            extract_pictures._sequential_action("old-video", "old-video", completed),
            "reuse",
        )
        self.assertEqual(
            extract_pictures._sequential_action("first", None, set()), "initialize"
        )
        with self.assertRaisesRegex(RuntimeError, "active and incomplete"):
            extract_pictures._sequential_action("other", "failed-video", completed)

    def test_current_video_falls_back_to_latest_completion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            current_file = root / "current-video.txt"
            completion_file = root / "completed-videos.txt"
            completion_file.write_text("first\nlatest\n", encoding="utf-8")

            self.assertEqual(
                extract_pictures._current_video_id(current_file, completion_file),
                "latest",
            )
            extract_pictures._set_current_video_id("active", current_file)
            self.assertEqual(
                extract_pictures._current_video_id(current_file, completion_file),
                "active",
            )

    def test_cache_clear_preserves_only_gitkeep(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            (cache / ".gitkeep").write_text("", encoding="utf-8")
            (cache / "video.mp4").write_bytes(b"media")
            (cache / "video.mp4.part").write_bytes(b"partial")
            nested = cache / "fragments"
            nested.mkdir()
            (nested / "fragment").write_bytes(b"fragment")

            extract_pictures._clear_download_cache(cache)

            self.assertEqual([path.name for path in cache.iterdir()], [".gitkeep"])


class CompletedVideoTests(unittest.TestCase):
    source = "https://www.youtube.com/watch?v=abc123"

    def test_youtube_id_is_read_from_supported_urls(self) -> None:
        self.assertEqual(extract_pictures._youtube_video_id(self.source), "abc123")
        self.assertEqual(
            extract_pictures._youtube_video_id("https://youtu.be/xyz789"), "xyz789"
        )
        self.assertIsNone(extract_pictures._youtube_video_id("video.mp4"))

    def test_completed_ids_are_stored_once_in_plain_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            completion_file = Path(temporary) / "completed-videos.txt"
            extract_pictures._mark_video_completed("abc123", completion_file)
            extract_pictures._mark_video_completed("abc123", completion_file)
            extract_pictures._mark_video_completed("xyz789", completion_file)

            self.assertEqual(
                completion_file.read_text(encoding="utf-8"), "abc123\nxyz789\n"
            )
            self.assertEqual(
                extract_pictures._completed_video_ids(completion_file),
                {"abc123", "xyz789"},
            )

    def test_mark_completed_repairs_a_missing_trailing_newline(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            completion_file = Path(temporary) / "completed-videos.txt"
            completion_file.write_text("abc123", encoding="utf-8")

            extract_pictures._mark_video_completed("xyz789", completion_file)

            self.assertEqual(
                completion_file.read_text(encoding="utf-8"), "abc123\nxyz789\n"
            )

    def test_main_stops_before_source_resolution_when_completed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "pictures"
            with mock.patch.object(
                extract_pictures, "_completed_video_ids", return_value={"abc123"}
            ), mock.patch.object(
                extract_pictures, "_resolve_source"
            ) as resolve_source:
                result = extract_pictures.main(
                    [self.source, "--output-dir", str(output)]
                )

            self.assertEqual(result, 0)
            resolve_source.assert_not_called()


class ArgumentValidationTests(unittest.TestCase):
    def test_invalid_numeric_arguments_are_rejected_up_front(self) -> None:
        invalid_options = [
            ["--sample-interval", "0"],
            ["--window-seconds", "0"],
            ["--min-scene-duration", "0"],
            ["--persist-samples", "0"],
            ["--threshold", "0"],
            ["--duplicate-threshold", "0"],
            ["--analysis-width", "31"],
            ["--settle-seconds", "-1"],
            ["--download-height", "0"],
            ["--download-attempt-timeout", "0"],
            ["--final-height", "0"],
            ["--max-duration", "0"],
        ]

        for option in invalid_options:
            with self.subTest(option=option[0]):
                args = extract_pictures.build_parser().parse_args(["video.mp4", *option])
                with self.assertRaises(ValueError):
                    extract_pictures._validate_args(args)

    def test_default_arguments_are_valid(self) -> None:
        args = extract_pictures.build_parser().parse_args(["video.mp4"])
        extract_pictures._validate_args(args)


if __name__ == "__main__":
    unittest.main()
