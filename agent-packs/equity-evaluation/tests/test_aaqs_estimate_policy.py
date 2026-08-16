import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "compute_aaqs.py"


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def estimates(origins=("internal", "internal", "internal")):
    years = (2025, 2026, 2027)
    return {
        "estimates": [
            {
                "fiscal_year": year,
                "revenue": {"value": value, "origin": origin},
                "ebit": {"value": ebit, "origin": origin},
            }
            for year, value, ebit, origin in zip(years, (100, 110, 121), (20, 22, 24), origins)
        ]
    }


CRITERIA = {
    "criteria": [
        {"id": "one", "label": "One", "metric_key": "metric_one", "operator": "gt", "threshold": 0},
        {"id": "two", "label": "Revenue forecast", "metric_key": "revenue_cagr_next_3y", "operator": "gt", "threshold": 5},
        {"id": "three", "label": "Three", "metric_key": "metric_three", "operator": "gt", "threshold": 0},
        {"id": "four", "label": "EBIT forecast", "metric_key": "ebit_cagr_next_3y", "operator": "gt", "threshold": 5},
    ]
}


class EstimatePolicyTests(unittest.TestCase):
    def run_aaqs(self, estimate_data, policy="sourced-only"):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            input_path = directory / "metrics.json"
            estimates_path = directory / "estimates.json"
            criteria_path = directory / "criteria.json"
            output_path = directory / "aaqs.json"
            write_json(input_path, {"ticker": "TEST", "metric_one": 1, "metric_three": 1})
            write_json(estimates_path, estimate_data)
            write_json(criteria_path, CRITERIA)
            command = [
                sys.executable, str(SCRIPT), "--in", str(input_path),
                "--estimates", str(estimates_path), "--criteria", str(criteria_path),
                "--estimate-policy", policy, "--out", str(output_path),
            ]
            completed = subprocess.run(command, capture_output=True, text=True)
            return completed, json.loads(output_path.read_text(encoding="utf-8")) if output_path.exists() else None

    def test_sourced_only_blocks_internal_estimates(self):
        completed, result = self.run_aaqs(estimates())
        self.assertEqual(completed.returncode, 0, completed.stderr)
        for criterion in (result["criteria"][1], result["criteria"][3]):
            self.assertEqual(criterion["status"], "indeterminate")
            self.assertIsNone(criterion["score"])
            self.assertEqual(criterion["estimate_origin"], "internal")
            self.assertFalse(criterion["flagged"])

    def test_allow_internal_scores_and_flags(self):
        completed, result = self.run_aaqs(estimates(), "allow-internal")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        for criterion in (result["criteria"][1], result["criteria"][3]):
            self.assertEqual(criterion["status"], "scored")
            self.assertEqual(criterion["score"], 1)
            self.assertEqual(criterion["estimate_policy"], "allow-internal")
            self.assertTrue(criterion["flagged"])

    def test_sourced_origins_score_without_flag(self):
        completed, result = self.run_aaqs(estimates(("consensus", "consensus", "consensus")), "sourced-only")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(result["criteria"][1]["estimate_origin"], "consensus")
        self.assertFalse(result["criteria"][1]["flagged"])

    def test_mixed_origins_are_flagged(self):
        completed, result = self.run_aaqs(estimates(("guidance", "consensus", "consensus")), "allow-internal")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(result["criteria"][1]["estimate_origin"], "mixed")
        self.assertTrue(result["criteria"][1]["flagged"])

    def test_missing_origin_is_rejected(self):
        data = estimates()
        del data["estimates"][1]["revenue"]["origin"]
        completed, result = self.run_aaqs(data)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)
        self.assertIn("missing required origin", completed.stderr)


if __name__ == "__main__":
    unittest.main()
