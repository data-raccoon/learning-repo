from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load_module("run_speed", ROOT / "scripts" / "run_speed.py")
report = load_module("report", ROOT / "scripts" / "report.py")


class BenchmarkTests(unittest.TestCase):
    def test_config_resolves_all_prompts(self) -> None:
        config = json.loads((ROOT / "config" / "2026-08-28_8k.json").read_text(encoding="utf-8"))
        self.assertEqual(len(config["models"]), 6)
        self.assertTrue(config["system_prompt"])
        prompts = [runner.render_prompt(scenario) for scenario in config["scenarios"]]
        self.assertTrue(all(prompt for prompt in prompts))
        self.assertGreater(len(prompts[0]), 1_000)

    def test_unload_model_requests_immediate_unload(self) -> None:
        calls = []

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def read(self):
                return b"{}"

        original_request = runner.request

        def fake_request(endpoint, path, payload):
            calls.append((endpoint, path, payload))
            return Response()

        runner.request = fake_request
        try:
            runner.unload_model("http://127.0.0.1:11434", "granite4.2:8b")
        finally:
            runner.request = original_request

        self.assertEqual(
            calls,
            [("http://127.0.0.1:11434", "/api/generate", {"model": "granite4.2:8b", "keep_alive": 0, "stream": False})],
        )

    def test_nearest_rank_percentile(self) -> None:
        self.assertEqual(report.percentile_nearest_rank([1.0, 2.0, 3.0, 4.0, 5.0], 0.95), 5.0)

    def test_summary_ignores_warmups(self) -> None:
        records = [
            {"record_type": "warmup", "scored": False, "model": "a", "scenario": "x", "metrics": {}},
            {"record_type": "measurement", "scored": True, "model": "a", "scenario": "x", "metrics": {"ttft_ms": 10, "prompt_eval_tok_s": 20, "generation_tok_s": 30, "client_wall_ms": 40}},
            {"record_type": "measurement", "scored": True, "model": "a", "scenario": "x", "metrics": {"ttft_ms": 20, "prompt_eval_tok_s": 40, "generation_tok_s": 60, "client_wall_ms": 80}},
        ]
        row = report.summarize(records)[0]
        self.assertEqual(row["samples"], 2)
        self.assertEqual(row["generation_tok_s_median"], 45)

    def test_reports_scored_and_warmup_aggregates_separately(self) -> None:
        records = [
            {"record_type": "warmup", "scored": False, "model": "a", "metrics": {"ttft_ms": 5, "prompt_eval_tok_s": 1, "generation_tok_s": 2, "client_wall_ms": 6}, "request_settings": {"keep_alive": "30m", "options": {"num_predict": 16}}},
            {"record_type": "measurement", "scored": True, "model": "a", "scenario": "x", "metrics": {"ttft_ms": 10, "prompt_eval_tok_s": 20, "generation_tok_s": 30, "client_wall_ms": 40}, "request_settings": {"keep_alive": "30m", "options": {"num_predict": 512}}},
            {"record_type": "measurement", "scored": True, "model": "a", "scenario": "x", "metrics": {"ttft_ms": 20, "prompt_eval_tok_s": 40, "generation_tok_s": 60, "client_wall_ms": 80}, "request_settings": {"keep_alive": "30m", "options": {"num_predict": 512}}},
        ]
        scored = report.summarize(records)
        warmups = report.summarize_warmups(records)
        machine = report.machine_report(records, [Path("run.jsonl")])
        self.assertEqual(scored[0]["samples"], 2)
        self.assertEqual(warmups[0]["samples"], 1)
        self.assertEqual(machine["scored_sample_count"], 2)
        self.assertEqual(machine["warmup_count"], 1)
        self.assertEqual(len(machine["scored_aggregates"]), 1)
        self.assertEqual(len(machine["warmup_aggregates"]), 1)


if __name__ == "__main__":
    unittest.main()
