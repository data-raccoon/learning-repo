from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "vibe_tools"))

import replace_file_policy  # noqa: E402


class ReplaceFileToolTests(unittest.TestCase):
    def test_replaces_only_an_existing_exact_write_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            allowed = target / "allowed.txt"
            allowed.write_text("before\n", encoding="utf-8")
            environment = {
                "SMALL_CONTEXT_TARGET": str(target),
                "SMALL_CONTEXT_WRITE_ROOTS": '["allowed.txt"]',
            }
            with patch.dict(os.environ, environment, clear=False):
                result = replace_file_policy.replace_existing_file(
                    str(allowed), "after\n"
                )
            self.assertEqual("after\n", allowed.read_text(encoding="utf-8"))
            self.assertEqual(6, result["chars"])

    def test_rejects_a_file_outside_exact_write_roots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve()
            denied = target / "denied.txt"
            denied.write_text("before\n", encoding="utf-8")
            environment = {
                "SMALL_CONTEXT_TARGET": str(target),
                "SMALL_CONTEXT_WRITE_ROOTS": '["allowed.txt"]',
            }
            with patch.dict(os.environ, environment, clear=False):
                with self.assertRaisesRegex(
                    replace_file_policy.ReplacePolicyError, "exact admitted write root"
                ):
                    replace_file_policy.replace_existing_file(str(denied), "after\n")
            self.assertEqual("before\n", denied.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
