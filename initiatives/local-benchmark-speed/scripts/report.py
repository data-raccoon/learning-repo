"""Create human- and machine-readable aggregate reports from benchmark evidence."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any


METRICS = ("ttft_ms", "prompt_eval_tok_s", "generation_tok_s", "client_wall_ms")
DETAIL_METRICS = METRICS + (
    "prompt_eval_duration_ms",
    "generation_duration_ms",
    "time_to_last_visible_ms",
    "visible_chunk_gap_ms_median",
)


def percentile_nearest_rank(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[index]


def metric_value(record: dict[str, Any], metric: str) -> float | None:
    metrics = record["metrics"]
    if metric in metrics:
        return metrics.get(metric)
    ollama = metrics.get("ollama", {})
    if metric == "prompt_eval_duration_ms":
        duration = ollama.get("prompt_eval_duration")
        return None if duration is None else duration / 1_000_000
    if metric == "generation_duration_ms":
        duration = ollama.get("eval_duration")
        return None if duration is None else duration / 1_000_000
    if metric == "prompt_eval_tok_s":
        count, duration = ollama.get("prompt_eval_count"), ollama.get("prompt_eval_duration")
    elif metric == "generation_tok_s":
        count, duration = ollama.get("eval_count"), ollama.get("eval_duration")
    else:
        return None
    if not count or not duration:
        return None
    return count / (duration / 1_000_000_000)


def request_settings(record: dict[str, Any]) -> dict[str, Any]:
    settings = record.get("request_settings")
    if settings is not None:
        return settings
    return {"options": record.get("options", {})}


def settings_key(record: dict[str, Any]) -> str:
    return json.dumps(request_settings(record), sort_keys=True, separators=(",", ":"))


def aggregate(records: list[dict[str, Any]], record_type: str) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if record.get("record_type") != record_type:
            continue
        scenario = record.get("scenario") if record_type == "measurement" else "warmup"
        grouped[(record["model"], scenario, settings_key(record))].append(record)

    rows: list[dict[str, Any]] = []
    for (model, scenario, _), group in sorted(grouped.items()):
        row: dict[str, Any] = {
            "model": model,
            "scenario": scenario,
            "samples": len(group),
            "model_digest": group[0].get("model_digest"),
            "request_settings": request_settings(group[0]),
        }
        for metric in DETAIL_METRICS:
            values = [value for item in group if (value := metric_value(item, metric)) is not None]
            row[f"{metric}_median"] = round(median(values), 3) if values else None
            row[f"{metric}_p50"] = row[f"{metric}_median"]
            row[f"{metric}_p90"] = round(percentile_nearest_rank(values, 0.90), 3) if values else None
            row[f"{metric}_p95"] = round(percentile_nearest_rank(values, 0.95), 3) if values else None
            row[f"{metric}_p99"] = round(percentile_nearest_rank(values, 0.99), 3) if values else None
        rows.append(row)
    return rows


def summarize(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return aggregate(records, "measurement")


def summarize_warmups(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return aggregate(records, "warmup")


def summarize_resources(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for record in records:
        if record.get("record_type") != "measurement":
            continue
        for gpu in record.get("metrics", {}).get("resource_after", {}).get("gpus", []):
            index = int(gpu["index"])
            for key in ("utilization_gpu_pct", "memory_used_mb", "memory_total_mb", "power_draw_w", "temperature_c"):
                if gpu.get(key) is not None:
                    grouped[index][key].append(float(gpu[key]))
    rows = []
    for index, values in sorted(grouped.items()):
        utilization = values["utilization_gpu_pct"]
        power = values["power_draw_w"]
        rows.append(
            {
                "gpu": index,
                "samples": len(utilization),
                "utilization_median": round(median(utilization), 3) if utilization else None,
                "utilization_p95": round(percentile_nearest_rank(utilization, 0.95), 3) if utilization else None,
                "memory_used_max": round(max(values["memory_used_mb"]), 3) if values["memory_used_mb"] else None,
                "memory_total": round(max(values["memory_total_mb"]), 3) if values["memory_total_mb"] else None,
                "power_median": round(median(power), 3) if power else None,
                "power_p95": round(percentile_nearest_rank(power, 0.95), 3) if power else None,
                "temperature_max": round(max(values["temperature_c"]), 3) if values["temperature_c"] else None,
            }
        )
    return rows


def format_settings(settings: dict[str, Any]) -> str:
    parts = []
    for key in ("keep_alive", "think", "stream"):
        if key in settings:
            parts.append(f"{key}={settings[key]}")
    options = settings.get("options", {})
    parts.extend(f"{key}={options[key]}" for key in sorted(options))
    return "; ".join(parts).replace("|", "/") or "-"


def metric_cell(row: dict[str, Any], metric: str, detailed: bool) -> str:
    suffixes = ("p50", "p90", "p95", "p99") if detailed else ("median", "p95")
    return " / ".join(str(row[f"{metric}_{suffix}"]) for suffix in suffixes)


def markdown(
    rows: list[dict[str, Any]],
    detailed: bool = False,
    resources: list[dict[str, Any]] | None = None,
    warmup_rows: list[dict[str, Any]] | None = None,
) -> str:
    lines = [
        "# Local model speed report",
        "",
        "Metrics are aggregated by model, scenario, and identical request settings. Warm-ups are reported separately.",
        "",
    ]
    if detailed:
        lines[2] = "Detailed report: metrics show p50 / p90 / p95 / p99. Groups use identical model, scenario, and request settings."

    scenarios = sorted({row["scenario"] for row in rows})
    for scenario in scenarios:
        lines.extend([f"## Scored samples: {scenario}", ""])
        if detailed:
            lines.extend([
                "| Model | Settings | Samples | TTFT p50 / p90 / p95 / p99 (ms) | Prompt eval p50 / p90 / p95 / p99 (tok/s) | Generation p50 / p90 / p95 / p99 (tok/s) | Wall p50 / p90 / p95 / p99 (ms) |",
                "|---|---|---:|---:|---:|---:|---:|",
            ])
        else:
            lines.extend([
                "| Model | Settings | Samples | TTFT median / p95 (ms) | Prompt eval median / p95 (tok/s) | Generation median / p95 (tok/s) | Wall median / p95 (ms) |",
                "|---|---|---:|---:|---:|---:|---:|",
            ])
        for row in [item for item in rows if item["scenario"] == scenario]:
            lines.append(
                f"| {row['model']} | {format_settings(row['request_settings'])} | {row['samples']} | "
                f"{metric_cell(row, 'ttft_ms', detailed)} | {metric_cell(row, 'prompt_eval_tok_s', detailed)} | "
                f"{metric_cell(row, 'generation_tok_s', detailed)} | {metric_cell(row, 'client_wall_ms', detailed)} |"
            )
        lines.append("")

    if warmup_rows:
        lines.extend(["## Warm-ups", "", "Warm-ups are aggregated separately using the same request-setting and metric columns.", ""])
        if detailed:
            lines.extend([
                "| Model | Settings | Samples | TTFT p50 / p90 / p95 / p99 (ms) | Prompt eval p50 / p90 / p95 / p99 (tok/s) | Generation p50 / p90 / p95 / p99 (tok/s) | Wall p50 / p90 / p95 / p99 (ms) |",
                "|---|---|---:|---:|---:|---:|---:|",
            ])
        else:
            lines.extend([
                "| Model | Settings | Samples | TTFT median / p95 (ms) | Prompt eval median / p95 (tok/s) | Generation median / p95 (tok/s) | Wall median / p95 (ms) |",
                "|---|---|---:|---:|---:|---:|---:|",
            ])
        for row in warmup_rows:
            lines.append(
                f"| {row['model']} | {format_settings(row['request_settings'])} | {row['samples']} | "
                f"{metric_cell(row, 'ttft_ms', detailed)} | {metric_cell(row, 'prompt_eval_tok_s', detailed)} | "
                f"{metric_cell(row, 'generation_tok_s', detailed)} | {metric_cell(row, 'client_wall_ms', detailed)} |"
            )
        lines.append("")

    if detailed and resources:
        lines.extend([
            "## GPU resource telemetry",
            "",
            "| GPU | Samples | Utilization median / p95 (%) | Memory used max / total (MB) | Power median / p95 (W) | Temperature max (C) |",
            "|---:|---:|---:|---:|---:|---:|",
        ])
        for row in resources:
            lines.append(f"| {row['gpu']} | {row['samples']} | {row['utilization_median']} / {row['utilization_p95']} | {row['memory_used_max']} / {row['memory_total']} | {row['power_median']} / {row['power_p95']} | {row['temperature_max']} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def machine_report(records: list[dict[str, Any]], sources: list[Path]) -> dict[str, Any]:
    metadata = next((record for record in records if record.get("record_type") == "metadata"), {})
    scored_count = sum(1 for record in records if record.get("record_type") == "measurement" and record.get("scored"))
    warmup_count = sum(1 for record in records if record.get("record_type") == "warmup")
    return {
        "report_schema_version": 1,
        "source_jsonl": [str(source) for source in sources],
        "run_id": metadata.get("run_id"),
        "metadata": metadata,
        "scored_sample_count": scored_count,
        "warmup_count": warmup_count,
        "scored_aggregates": summarize(records),
        "warmup_aggregates": summarize_warmups(records),
        "gpu_resources": summarize_resources(records),
    }


def write_machine_report(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="+", help="One or more raw JSONL files from run_speed.py")
    parser.add_argument("--output", type=Path, help="Markdown report output")
    parser.add_argument("--json-output", type=Path, help="Machine-readable JSON report output")
    parser.add_argument("--detailed", action="store_true")
    args = parser.parse_args()
    records = []
    for input_path in args.input:
        records.extend(json.loads(line) for line in input_path.read_text(encoding="utf-8").splitlines() if line)
    rows = summarize(records)
    warmup_rows = summarize_warmups(records)
    if not rows:
        parser.error("input has no scored measurement records")
    content = markdown(rows, detailed=args.detailed, resources=summarize_resources(records), warmup_rows=warmup_rows)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8")
        print(f"Human report: {args.output}")
    else:
        print(content, end="")
    if args.json_output:
        write_machine_report(args.json_output, machine_report(records, args.input))
        print(f"Machine report: {args.json_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
