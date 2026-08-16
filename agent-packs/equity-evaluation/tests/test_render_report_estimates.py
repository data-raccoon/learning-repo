import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "render_report.py"


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


class RenderEstimateTests(unittest.TestCase):
    def test_internal_warning_labels_and_divergence(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            metrics = directory / "metrics.json"
            aaqs = directory / "aaqs.json"
            valuation = directory / "valuation.json"
            template = directory / "template.md"
            disclosure = directory / "disclosure.md"
            output = directory / "report.md"
            write_json(metrics, {"ticker": "TEST"})
            write_json(aaqs, {"criteria": [
                {"label": "Historical revenue", "status": "pass"},
                {"label": "Revenue CAGR", "status": "scored", "score": 1, "estimate_origin": "internal", "estimate_policy": "sourced-only", "flagged": True},
                {"label": "Historical EBIT", "status": "pass"},
                {"label": "EBIT CAGR", "status": "indeterminate", "estimate_origin": "mixed", "estimate_policy": "sourced-only", "flagged": True},
            ]})
            write_json(valuation, {"divergence": {
                "revenue": {"fy+1": {"internal": 110, "sourced": 105, "relative_difference": 0.0476, "flag": True}}
            }})
            template.write_text("# Report\n\n## AAQS\n{{aaqs}}\n\n## Valuation\n{{valuation}}", encoding="utf-8")
            disclosure.write_text("Disclosure", encoding="utf-8")
            command = [
                sys.executable, str(SCRIPT), "--metrics", str(metrics), "--aaqs", str(aaqs),
                "--valuation", str(valuation), "--template", str(template),
                "--disclosure", str(disclosure), "--out", str(output),
            ]
            completed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            report = output.read_text(encoding="utf-8")
            self.assertIn("Internal estimates used", report)
            self.assertIn("Internal projections are analyst assumptions, not sourced consensus.", report)
            self.assertIn("Internal estimate", report)
            self.assertIn("Mixed", report)
            self.assertIn("Indeterminate — sourced-only policy", report)
            self.assertIn("Projection divergence", report)
            self.assertIn("**FLAG**", report)


if __name__ == "__main__":
    unittest.main()
