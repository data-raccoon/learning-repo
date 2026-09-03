"""Build a combined Markdown report from the local speed and ability outputs.

The script reads benchmark artifacts; it does not run Ollama or lm-eval. By
default it uses the pre-aggregated all-runs speed report and aggregates every
result file for each ability-benchmark model. Missing speed output is reported explicitly
so the report remains useful while a benchmark is still in progress.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parent
DEFAULT_SPEED_ROOT = ROOT.parent / "local-benchmark-speed" / "results" / "runs" / "all-runs.report.json"
DEFAULT_ABILITY_ROOT = ROOT.parent / "local-benchmark-ability" / "results"
DEFAULT_OUTPUT = ROOT / "report.md"

SPEED_METRICS = ("ttft_ms", "prompt_eval_tok_s", "generation_tok_s")


def as_number(value: Any) -> float | None:
    """Return numeric JSON values, treating lm-eval's N/A values as missing."""

    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def file_timestamp(path: Path) -> datetime:
    match = re.search(r"(?:results|samples)_(.+?)(?:\.jsonl?|$)", path.name)
    if match:
        parsed = timestamp(match.group(1))
        if parsed:
            return parsed
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)


def relative_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.parent.parent).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Warning: could not read {path}: {exc}", file=sys.stderr)
        return None
    return payload if isinstance(payload, dict) else None


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print(f"Warning: could not read {path}: {exc}", file=sys.stderr)
        return records
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"Warning: ignoring malformed JSON at {path}:{line_number}: {exc}", file=sys.stderr)
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def input_files(source: Path, pattern: str) -> list[Path]:
    if source.is_file():
        return [source] if source.match(pattern) else []
    if not source.is_dir():
        return []
    return sorted(source.rglob(pattern))


def percentile_nearest_rank(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
    return ordered[index]


def speed_metric(record: dict[str, Any], metric: str) -> float | None:
    metrics = record.get("metrics", {})
    if not isinstance(metrics, dict):
        return None
    value = as_number(metrics.get(metric))
    if value is not None:
        return value
    ollama = metrics.get("ollama", {})
    if not isinstance(ollama, dict):
        return None
    rate_keys = {
        "prompt_eval_tok_s": ("prompt_eval_count", "prompt_eval_duration"),
        "generation_tok_s": ("eval_count", "eval_duration"),
    }
    if metric in rate_keys:
        count_key, duration_key = rate_keys[metric]
        count = as_number(ollama.get(count_key))
        duration = as_number(ollama.get(duration_key))
        if count is not None and duration:
            return count / (duration / 1_000_000_000)
        return None
    duration_key = {
        "prompt_eval_duration_ms": "prompt_eval_duration",
        "generation_duration_ms": "eval_duration",
    }.get(metric)
    duration = as_number(ollama.get(duration_key)) if duration_key else None
    return None if duration is None else duration / 1_000_000


def display_scenario(scenario: str) -> str:
    return scenario.replace("-input", "-in").replace("-output", "-out")


def load_speed(source: Path) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[Path]]:
    """Load the pre-aggregated speed report, or fall back to raw JSONL runs."""

    report_path = source if source.is_file() and source.name.endswith(".report.json") else source / "all-runs.report.json" if source.is_dir() else None
    if report_path and report_path.is_file():
        payload = read_json(report_path)
        if payload:
            metadata = payload.get("metadata")
            if isinstance(metadata, dict):
                metadata = {**metadata, "_aggregate_report": True}
            else:
                metadata = {"_aggregate_report": True}
            rows: list[dict[str, Any]] = []
            for aggregate in payload.get("scored_aggregates", []):
                if not isinstance(aggregate, dict) or not aggregate.get("model"):
                    continue
                row = {
                    "model": str(aggregate["model"]),
                    "scenario": display_scenario(str(aggregate.get("scenario", "n/a"))),
                    "is_warmup": False,
                    "samples": int(as_number(aggregate.get("samples")) or 0),
                }
                for metric in SPEED_METRICS:
                    row[f"{metric}_median"] = as_number(aggregate.get(f"{metric}_median"))
                    row[f"{metric}_p95"] = as_number(aggregate.get(f"{metric}_p95"))
                rows.append(row)
            for aggregate in payload.get("warmup_aggregates", []):
                if not isinstance(aggregate, dict) or not aggregate.get("model"):
                    continue
                rows.append(
                    {
                        "model": str(aggregate["model"]),
                        "scenario": "WarmUp",
                        "is_warmup": True,
                        "samples": int(as_number(aggregate.get("samples")) or 0),
                        "client_wall_ms_median": as_number(aggregate.get("client_wall_ms_median")),
                        "client_wall_ms_p95": as_number(aggregate.get("client_wall_ms_p95")),
                    }
                )
            if rows:
                return metadata, rows, [report_path]

    paths = input_files(source, "*.jsonl")
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    metadata: dict[str, dict[str, Any]] = {}
    group_paths: dict[str, set[Path]] = defaultdict(set)

    for path in paths:
        records = read_jsonl(path)
        fallback_id = f"file:{path.resolve()}"
        for record in records:
            run_id = str(record.get("run_id") or fallback_id)
            groups[run_id].append(record)
            group_paths[run_id].add(path)
            if record.get("record_type") == "metadata":
                metadata[run_id] = record

    if not groups:
        return None, [], paths

    def group_key(run_id: str) -> tuple[datetime, datetime]:
        meta_time = timestamp(metadata.get(run_id, {}).get("created_at"))
        path_time = max((file_timestamp(path) for path in group_paths[run_id]), default=datetime.min.replace(tzinfo=timezone.utc))
        return meta_time or path_time, path_time

    selected_id = max(groups, key=group_key)
    return metadata.get(selected_id), groups[selected_id], sorted(group_paths[selected_id])


def summarize_speed(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, bool], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        record_type = record.get("record_type")
        is_warmup = record_type == "warmup"
        if not is_warmup and (record_type != "measurement" or not record.get("scored")):
            continue
        model = record.get("model")
        scenario = "WarmUp" if is_warmup else record.get("scenario")
        if model and scenario:
            grouped[(str(model), str(scenario), is_warmup)].append(record)

    rows: list[dict[str, Any]] = []
    ordered_groups = sorted(grouped.items(), key=lambda item: (item[0][0], not item[0][2], item[0][1]))
    for (model, scenario, is_warmup), group in ordered_groups:
        row: dict[str, Any] = {
            "model": model,
            "scenario": display_scenario(scenario) if not is_warmup else "WarmUp",
            "is_warmup": is_warmup,
            "samples": len(group),
        }
        metrics = ("client_wall_ms",) if is_warmup else SPEED_METRICS
        for metric in metrics:
            values = [value for item in group if (value := speed_metric(item, metric)) is not None]
            row[f"{metric}_median"] = median(values) if values else None
            row[f"{metric}_p95"] = percentile_nearest_rank(values, 0.95)
        rows.append(row)
    return rows


def infer_model(path: Path) -> str:
    """Recover the Ollama tag from lm-eval's model__tag result directory."""

    model_directory = path.parent.name
    if "__" in model_directory:
        return model_directory.replace("__", ":", 1)
    return path.parent.parent.name or model_directory


def load_ability(source: Path) -> tuple[list[dict[str, Any]], list[Path]]:
    """Aggregate every lm-eval result report by model and task.

    Each result contains an accuracy for ``sample_len`` examples. Converting
    that accuracy back to a count before summing gives the requested
    ``sum(yes) / sum(both)`` aggregate rather than an unweighted mean of
    percentages.
    """

    paths = input_files(source, "results_*.json")
    aggregate: dict[tuple[str, str], dict[str, Any]] = {}
    for path in paths:
        payload = read_json(path)
        if not payload:
            continue
        result_block = payload.get("results", {})
        if not isinstance(result_block, dict):
            continue
        model = infer_model(path)
        for task, result in sorted(result_block.items()):
            if not isinstance(result, dict):
                continue
            sample_count = as_number(result.get("sample_len"))
            samples = int(sample_count) if sample_count is not None and sample_count > 0 else 0
            key = (model, str(task))
            row = aggregate.setdefault(
                key,
                {
                    "model": model,
                    "task": str(task),
                    "reports": 0,
                    "samples": 0,
                    "strict_yes": 0.0,
                    "strict_both": 0,
                    "flexible_yes": 0.0,
                    "flexible_both": 0,
                    "source_times": [],
                },
            )
            row["reports"] += 1
            row["samples"] += samples
            row["source_times"].append(file_timestamp(path))
            for name, result_key in (("strict", "exact_match,strict-match"), ("flexible", "exact_match,flexible-extract")):
                score = as_number(result.get(result_key))
                if score is not None and samples:
                    row[f"{name}_yes"] += score * samples
                    row[f"{name}_both"] += samples

    rows: list[dict[str, Any]] = []
    for row in sorted(aggregate.values(), key=lambda item: (item["model"], item["task"])):
        output = {
            "model": row["model"],
            "task": row["task"],
            "reports": row["reports"],
            "samples": row["samples"],
            "source_start": min(row["source_times"]).isoformat(timespec="seconds") if row["source_times"] else "n/a",
            "source_end": max(row["source_times"]).isoformat(timespec="seconds") if row["source_times"] else "n/a",
        }
        for name in ("strict", "flexible"):
            both = row[f"{name}_both"]
            yes = row[f"{name}_yes"]
            score = yes / both if both else None
            output[name] = score
            output[f"{name}_stderr"] = math.sqrt(score * (1 - score) / both) if score is not None and both > 1 else None
        rows.append(output)
    return rows, paths


def format_number(value: Any, digits: int = 1) -> str:
    number = as_number(value)
    if number is None:
        return "n/a"
    return f"{number:.{digits}f}"


def format_percent(value: Any) -> str:
    number = as_number(value)
    return "n/a" if number is None else f"{number * 100:.1f}%"


def format_percent_with_error(value: Any, error: Any) -> str:
    number = as_number(value)
    if number is None:
        return "n/a"
    uncertainty = as_number(error)
    if uncertainty is None:
        return format_percent(number)
    return f"{number * 100:.1f}% +/- {uncertainty * 100:.1f}%"


def format_speed_value(row: dict[str, Any], metric: str) -> str:
    return f"{format_number(row[f'{metric}_median'])} +/- {format_number(row[f'{metric}_p95'])}"


def format_speed_median(row: dict[str, Any], metric: str) -> str:
    return format_number(row[f"{metric}_median"])


def markdown_report(
    speed_metadata: dict[str, Any] | None,
    speed_rows: list[dict[str, Any]],
    speed_paths: list[Path],
    ability_rows: list[dict[str, Any]],
    ability_paths: list[Path],
) -> str:
    models = sorted({row["model"] for row in speed_rows} | {row["model"] for row in ability_rows})
    ability_by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in ability_rows:
        ability_by_model[row["model"]].append(row)
    warmup_by_model = {row["model"]: row for row in speed_rows if row["is_warmup"]}

    lines = [
        "# Local model benchmark report",
        "",
        "This report is generated from the recorded speed and ability benchmark outputs.",
        "It does not rerun either benchmark.",
        "",
        "## Combined scorecard",
        "",
        "Speed values are median. Ability values use every available report: sum(correct) / sum(samples).",
        "",
        "| Model | Ability strict / flexible | Ability samples | SpeedScenario | TTFT (ms) | Prompt eval (tok/s) | Generation (tok/s) | WarmUp wall (ms) |",
        "|---|---:|---:|---|---:|---:|---:|---:|",
    ]

    speed_by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in speed_rows:
        if not row["is_warmup"]:
            speed_by_model[row["model"]].append(row)
    scored_speed_rows = [row for row in speed_rows if not row["is_warmup"]]

    for model in models:
        abilities = ability_by_model.get(model, [])
        ability = next((row for row in abilities if row["task"] == "gsm8k"), abilities[0] if abilities else None)
        if speed_by_model.get(model):
            speed_entries = speed_by_model[model]
        else:
            speed_entries = [None]
        for speed in speed_entries:
            lines.append(
                "| {model} | {ability} | {samples} | {scenario} | {ttft} | {prompt_eval} | {generation} | {warmup} |".format(
                    model=model,
                    ability=(f"{format_percent(ability['strict'])} / {format_percent(ability['flexible'])}" if ability else "n/a"),
                    samples=(str(ability["samples"]) if ability else "n/a"),
                    scenario=speed["scenario"] if speed else ("no speed measurement" if scored_speed_rows else "no speed run found"),
                    ttft=(format_speed_median(speed, "ttft_ms") if speed else "n/a"),
                    prompt_eval=(format_speed_median(speed, "prompt_eval_tok_s") if speed else "n/a"),
                    generation=(format_speed_median(speed, "generation_tok_s") if speed else "n/a"),
                    warmup=(format_speed_median(warmup_by_model[model], "client_wall_ms") if model in warmup_by_model else "n/a"),
                )
            )

    if not models:
        lines.append("| n/a | n/a | n/a | no benchmark output found | n/a | n/a | n/a | n/a |")
    lines.append("")

    lines.extend(
        [
            "## Ability benchmark",
            "",
            "All available `results_*.json` files are included. Each report contributes its reported correct count and sample count, so the aggregate is sum(correct) / sum(samples).",
            "",
            "| Model | Samples | Strict match | Flexible extract |",
            "|---|---:|---:|---:|",
        ]
    )
    for row in ability_rows:
        lines.append(
            f"| {row['model']} | {row['samples'] or 'n/a'} | "
            f"{format_percent_with_error(row['strict'], row['strict_stderr'])} | "
            f"{format_percent_with_error(row['flexible'], row['flexible_stderr'])} |"
        )
    if not ability_rows:
        lines.append("| n/a | 0 | no ability result found | n/a |")
    lines.append("")

    lines.extend(["## Speed benchmark", ""])
    if speed_metadata:
        expected = as_number(speed_metadata.get("runs_per_scenario"))
        configured_models = speed_metadata.get("models", [])
        model_count = len(configured_models) if isinstance(configured_models, list) else 0
        scenario_count = as_number(speed_metadata.get("scenario_count"))
        expected_measurements = int(expected * model_count * scenario_count) if expected and model_count and scenario_count else None
        actual_measurements = sum(int(row["samples"]) for row in scored_speed_rows)
        lines.extend(
            [
                f"Selected run: `{speed_metadata.get('run_id', 'unknown')}` "
                f"created `{speed_metadata.get('created_at', 'unknown')}`.",
                f"Configuration hash: `{speed_metadata.get('config_sha256', 'unknown')}`.",
                "",
            ]
        )
        if not speed_metadata.get("_aggregate_report") and expected_measurements and actual_measurements != expected_measurements:
            lines.extend(
                [
                    f"WARNING: selected speed run is incomplete: {actual_measurements} scored measurements "
                    f"were recorded across {len(scored_speed_rows)} model/scenario groups; the metadata expects "
                    f"{expected_measurements} scored measurements.",
                    "",
                ]
            )
    elif not speed_rows:
        lines.extend(["No speed JSONL run was found. Run the speed benchmark and regenerate this report.", ""])
    lines.extend(
        [
            "| Model | SpeedScenario | n | TTFT ms | Prompt tok/s | Generation tok/s | WarmUp wall ms |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in speed_rows:
        if row["is_warmup"]:
            continue
        warmup = warmup_by_model.get(row["model"])
        lines.append(
            f"| {row['model']} | {row['scenario']} | {row['samples']} | "
            f"{format_speed_value(row, 'ttft_ms')} | "
            f"{format_speed_value(row, 'prompt_eval_tok_s')} | "
            f"{format_speed_value(row, 'generation_tok_s')} | "
            f"{format_speed_value(warmup, 'client_wall_ms') if warmup else 'n/a'} |"
        )
    if not scored_speed_rows:
        lines.append("| n/a | n/a | n/a | n/a | n/a | n/a | no scored speed measurements |")
    lines.append("")

    lines.extend(
        [
            "## Inputs",
            "",
            f"- Speed files discovered: {len(speed_paths)}; selected files: {', '.join(f'`{relative_path(path)}`' for path in speed_paths) or 'none'}",
            f"- Ability files discovered and aggregated: {len(ability_paths)}; every usable report contributes to the ability table.",
            "- Speed and ability scores are shown side by side; no combined ranking is calculated because the metrics have different meanings and scales.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speed-input", type=Path, default=DEFAULT_SPEED_ROOT, help="Speed JSONL file or results directory")
    parser.add_argument("--ability-input", type=Path, default=DEFAULT_ABILITY_ROOT, help="Ability results directory")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Markdown output path, or '-' for stdout")
    parser.add_argument("--strict", action="store_true", help="Fail if either benchmark has no usable measurements")
    args = parser.parse_args(argv)

    speed_metadata, speed_records, speed_paths = load_speed(args.speed_input)
    speed_rows = speed_records if speed_records and "is_warmup" in speed_records[0] else summarize_speed(speed_records)
    ability_rows, ability_paths = load_ability(args.ability_input)

    if args.strict and (not speed_rows or not ability_rows):
        parser.error("both speed and ability outputs must contain usable benchmark data")

    content = markdown_report(speed_metadata, speed_rows, speed_paths, ability_rows, ability_paths)
    if str(args.output) == "-":
        print(content)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content + "\n", encoding="utf-8")
        print(f"Report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
