from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import edge_cookie_bridge as bridge  # noqa: E402
import extract_with_edge  # noqa: E402


class UrlValidationTests(unittest.TestCase):
    def test_accepts_youtube_https_hosts(self) -> None:
        self.assertTrue(bridge.is_youtube_url("https://www.youtube.com/watch?v=x"))
        self.assertTrue(bridge.is_youtube_url("https://youtube.com/robots.txt"))

    def test_rejects_lookalikes_and_http(self) -> None:
        self.assertFalse(bridge.is_youtube_url("http://www.youtube.com/watch?v=x"))
        self.assertFalse(bridge.is_youtube_url("https://youtube.com.example.test/"))
        self.assertFalse(bridge.is_youtube_url("https://notyoutube.com/"))


class ProtocolTests(unittest.TestCase):
    def test_message_round_trip(self) -> None:
        stream = io.BytesIO()
        expected = {"type": "get_cookies", "url": "https://www.youtube.com/"}
        bridge.write_message(stream, expected)
        stream.seek(0)
        self.assertEqual(bridge.read_message(stream), expected)

    def test_rejects_oversized_header(self) -> None:
        stream = io.BytesIO((bridge.MAX_MESSAGE_BYTES + 1).to_bytes(4, "little"))
        with self.assertRaises(bridge.BridgeError):
            bridge.read_message(stream)


class CookieFormatTests(unittest.TestCase):
    def test_writes_netscape_and_http_only_fields(self) -> None:
        lines = bridge.netscape_cookie_lines(
            [
                {
                    "domain": ".youtube.com",
                    "hostOnly": False,
                    "httpOnly": True,
                    "name": "SID",
                    "path": "/",
                    "secure": True,
                    "expirationDate": 1234.8,
                    "value": "secret",
                }
            ]
        )
        self.assertEqual(lines[0], "# Netscape HTTP Cookie File")
        self.assertEqual(
            lines[1],
            "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1234\tSID\tsecret",
        )

    def test_skips_injected_newline(self) -> None:
        lines = bridge.netscape_cookie_lines(
            [{"domain": ".youtube.com", "name": "SID\nBAD", "value": "x"}]
        )
        self.assertEqual(lines, ["# Netscape HTTP Cookie File"])


class ExtractorWrapperTests(unittest.TestCase):
    def test_wrapper_adds_authenticated_transport_defaults_and_removes_jar(self) -> None:
        cookie = {
            "domain": ".youtube.com",
            "hostOnly": False,
            "name": "SID",
            "path": "/",
            "secure": True,
            "value": "secret",
        }
        with tempfile.TemporaryDirectory() as temporary:
            extractor = Path(temporary) / "extractor.py"
            extractor.write_text("# test stub\n", encoding="utf-8")
            argv = [
                "extract_with_edge.py",
                "https://www.youtube.com/watch?v=abc123",
                "--extractor",
                str(extractor),
                "--force",
            ]
            with mock.patch.object(sys, "argv", argv), \
                 mock.patch.object(extract_with_edge, "request_cookies", return_value=[cookie]), \
                 mock.patch.object(
                     extract_with_edge.subprocess,
                     "run",
                     return_value=__import__("subprocess").CompletedProcess([], 0),
                 ) as run:
                self.assertEqual(extract_with_edge.main(), 0)

            command = run.call_args.args[0]
            self.assertIn("--youtube-player-client", command)
            self.assertIn("mweb", command)
            self.assertIn("--http-chunk-size", command)
            self.assertIn("10M", command)
            self.assertIn("--download-dir", command)
            self.assertIn("work/edge-downloads", command)
            self.assertEqual(run.call_args.kwargs["cwd"], extractor.resolve().parent)
            cookie_path = Path(command[command.index("--cookies-file") + 1])
            self.assertFalse(cookie_path.exists())


if __name__ == "__main__":
    unittest.main()
