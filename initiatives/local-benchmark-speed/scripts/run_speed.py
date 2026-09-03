"""Run a controlled, warm Ollama speed benchmark with no third-party packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "2026-08-28_8k.json"


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def render_prompt(scenario: dict[str, Any]) -> str:
    if "user_prompt" in scenario:
        return scenario["user_prompt"]
    context = scenario["context"]
    return context["prefix"] + context["unit"] * context["repeat"] + context["suffix"]


def request(endpoint: str, path: str, payload: dict[str, Any] | None = None) -> urllib.response.addinfourl:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    try:
        return urllib.request.urlopen(req)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama {path} failed ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot reach Ollama at {endpoint}: {exc.reason}") from exc


def list_models(endpoint: str) -> dict[str, dict[str, Any]]:
    with request(endpoint, "/api/tags") as response:
        payload = json.load(response)
    return {model["name"]: model for model in payload.get("models", [])}


def unload_model(endpoint: str, model: str) -> None:
    """Unload a model before warm-up without including unload time in metrics."""
    payload = {"model": model, "keep_alive": 0, "stream": False}
    with request(endpoint, "/api/generate", payload) as response:
        response.read()


def request_settings(config: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    return {
        "stream": True,
        "think": False,
        "keep_alive": config["keep_alive"],
        "options": options,
    }


def resource_snapshot() -> dict[str, float | int | str]:
    """Capture optional NVIDIA telemetry without affecting request timings."""
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=index,utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if result.returncode != 0 or not result.stdout.strip():
        return {}
    snapshots = []
    for line in result.stdout.splitlines():
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != 6:
            continue
        try:
            snapshots.append(
                {
                    "index": int(fields[0]),
                    "utilization_gpu_pct": float(fields[1]),
                    "memory_used_mb": float(fields[2]),
                    "memory_total_mb": float(fields[3]),
                    "power_draw_w": float(fields[4]),
                    "temperature_c": float(fields[5]),
                }
            )
        except ValueError:
            continue
    return {"gpus": snapshots}


def percentile_nearest_rank(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
    return round(ordered[index], 3)


def stream_chat(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
    resource_before = resource_snapshot()
    started = time.perf_counter_ns()
    first_visible_ns: int | None = None
    final: dict[str, Any] | None = None
    visible_parts: list[str] = []
    visible_times_ns: list[int] = []
    with request(endpoint, "/api/chat", payload) as response:
        for raw_line in response:
            if not raw_line.strip():
                continue
            chunk = json.loads(raw_line)
            content = chunk.get("message", {}).get("content", "")
            if content:
                now = time.perf_counter_ns()
                if first_visible_ns is None:
                    first_visible_ns = now
                visible_times_ns.append(now)
                visible_parts.append(content)
            if chunk.get("done"):
                final = chunk
    finished = time.perf_counter_ns()
    if final is None:
        raise RuntimeError("Ollama stream ended without a final response record")
    visible_gaps_ms = [
        (later - earlier) / 1_000_000
        for earlier, later in zip(visible_times_ns, visible_times_ns[1:])
    ]
    ollama = {
        key: final.get(key)
        for key in ("total_duration", "load_duration", "prompt_eval_count", "prompt_eval_duration", "eval_count", "eval_duration", "done_reason")
    }
    return {
        "client_wall_ms": round((finished - started) / 1_000_000, 3),
        "ttft_ms": None if first_visible_ns is None else round((first_visible_ns - started) / 1_000_000, 3),
        "time_to_last_visible_ms": None if not visible_times_ns else round((visible_times_ns[-1] - started) / 1_000_000, 3),
        "visible_chunk_count": len(visible_times_ns),
        "visible_content_chars": len("".join(visible_parts)),
        "visible_chunk_gap_ms_median": percentile_nearest_rank(visible_gaps_ms, 0.5),
        "visible_chunk_gap_ms_p95": percentile_nearest_rank(visible_gaps_ms, 0.95),
        "response_sha256": sha256_text("".join(visible_parts)),
        "resource_before": resource_before,
        "resource_after": resource_snapshot(),
        "ollama": ollama,
    }


def rate(count: int | None, duration_ns: int | None) -> float | None:
    if not count or not duration_ns:
        return None
    return round(count / (duration_ns / 1_000_000_000), 3)


def model_metadata(model: dict[str, Any]) -> dict[str, Any]:
    return {key: model.get(key) for key in ("name", "digest", "size", "modified_at", "details")}


def host_metadata() -> dict[str, str]:
    try:
        ollama_version = subprocess.run(
            ["ollama", "--version"], capture_output=True, text=True, check=False, timeout=10
        ).stdout.strip()
    except OSError:
        ollama_version = "unavailable"
    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "processor": platform.processor() or "unknown",
        "ollama_version": ollama_version,
        "computer_name": os.environ.get("COMPUTERNAME", "unknown"),
    }


def write_record(output: Path, record: dict[str, Any]) -> None:
    with output.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def expand_scenarios(config: dict[str, Any]) -> list[dict[str, Any]]:
    matrix = config.get("matrix")
    if not matrix:
        return config["scenarios"]
    scenarios: list[dict[str, Any]] = []
    for prompt_level in matrix["prompt_levels"]:
        for output_level in matrix["output_levels"]:
            scenario_id = f"{prompt_level['id']}-{output_level['id']}"
            scenarios.append(
                {
                    "id": scenario_id,
                    "description": f"{prompt_level['description']} × {output_level['description']}",
                    "num_predict": output_level["num_predict"],
                    "context": {
                        "prefix": matrix["prefix"],
                        "unit": matrix["unit"],
                        "repeat": prompt_level["repeat"],
                        "suffix": matrix["suffix"] + " " + output_level["request"],
                    },
                }
            )
    return scenarios


def run(config: dict[str, Any], output: Path, runs: int) -> None:
    endpoint = config["endpoint"]
    available = list_models(endpoint)
    missing = [name for name in config["models"] if name not in available]
    if missing:
        raise RuntimeError(f"Configured model(s) unavailable: {', '.join(missing)}")

    run_id = str(uuid.uuid4())
    scenarios = expand_scenarios(config)
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "record_type": "metadata",
        "run_id": run_id,
        "created_at": utc_now(),
        "config_sha256": sha256_text(json.dumps(config, sort_keys=True)),
        "system_prompt_sha256": sha256_text(config["system_prompt"]),
        "runs_per_scenario": runs,
        "scenario_count": len(scenarios),
        "unload_before_warmup": True,
        "host": host_metadata(),
        "models": [model_metadata(available[name]) for name in config["models"]],
    }
    write_record(output, metadata)

    for model_name in config["models"]:
        unload_model(endpoint, model_name)
        warm_options = {**config["options"], "num_predict": 16}
        warm_settings = request_settings(config, warm_options)
        warm_payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": config["system_prompt"]},
                {"role": "user", "content": config["warmup_prompt"]},
            ],
            **warm_settings,
        }
        warm_metrics = stream_chat(endpoint, warm_payload)
        warm_ollama = warm_metrics["ollama"]
        warm_metrics["prompt_eval_tok_s"] = rate(warm_ollama["prompt_eval_count"], warm_ollama["prompt_eval_duration"])
        warm_metrics["generation_tok_s"] = rate(warm_ollama["eval_count"], warm_ollama["eval_duration"])
        write_record(output, {
            "record_type": "warmup", "run_id": run_id, "created_at": utc_now(),
            "model": model_name, "model_digest": available[model_name].get("digest"),
            "scored": False, "unloaded_before_warmup": True,
            "system_prompt_sha256": sha256_text(config["system_prompt"]),
            "warmup_prompt_sha256": sha256_text(config["warmup_prompt"]),
            "options": warm_options, "request_settings": warm_settings, "metrics": warm_metrics,
        })

        for scenario in scenarios:
            prompt = render_prompt(scenario)
            for repetition in range(1, runs + 1):
                options = {**config["options"], "num_predict": scenario["num_predict"]}
                settings = request_settings(config, options)
                payload = {
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": config["system_prompt"]},
                        {"role": "user", "content": prompt},
                    ],
                    **settings,
                }
                metrics = stream_chat(endpoint, payload)
                ollama = metrics["ollama"]
                metrics["prompt_eval_tok_s"] = rate(ollama["prompt_eval_count"], ollama["prompt_eval_duration"])
                metrics["generation_tok_s"] = rate(ollama["eval_count"], ollama["eval_duration"])
                record = {
                    "record_type": "measurement", "run_id": run_id, "created_at": utc_now(),
                    "model": model_name, "model_digest": available[model_name].get("digest"),
                    "scenario": scenario["id"], "repetition": repetition, "scored": True,
                    "system_prompt_sha256": sha256_text(config["system_prompt"]),
                    "user_prompt_sha256": sha256_text(prompt), "options": options,
                    "request_settings": settings, "metrics": metrics,
                }
                write_record(output, record)
                print(f"{model_name} | {scenario['id']} | {repetition}/{runs} | {metrics['generation_tok_s']} tok/s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    output = args.output or ROOT / "results" / "runs" / f"speed-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    try:
        run(config, output, args.runs)
        report_script = ROOT / "scripts" / "report.py"
        evidence_files = sorted(output.parent.glob("*.jsonl"))
        markdown_output = output.parent / "all-runs.md"
        machine_output = output.parent / "all-runs.report.json"
        subprocess.run(
            [
                sys.executable,
                str(report_script),
                *[str(path.resolve()) for path in evidence_files],
                "--output",
                str(markdown_output.resolve()),
                "--json-output",
                str(machine_output.resolve()),
            ],
            check=True,
        )
    except RuntimeError as exc:
        print(f"Benchmark failed: {exc}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        print(f"Report generation failed with exit code {exc.returncode}", file=sys.stderr)
        return 1
    print(f"Raw evidence: {output}")
    print(f"Human report: {markdown_output}")
    print(f"Machine report: {machine_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
