"""Create weekly mean Rhine discharge data from the PEGELONLINE CSV export."""

from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT = SCRIPT_DIR / "pegelonline-kln-Q-20000101-20260811.csv"
DEFAULT_OUTPUT = SCRIPT_DIR / "weekly_data.json"
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M"


def aggregate_weekly(csv_path: Path) -> list[dict[str, str | float]]:
    """Return Monday-based weekly averages, including partial edge weeks."""
    totals: dict[str, Decimal] = defaultdict(Decimal)
    counts: dict[str, int] = defaultdict(int)

    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file, delimiter=";")
        if reader.fieldnames != ["timestamp", "value"]:
            raise ValueError(
                f"Expected CSV columns 'timestamp;value', got {reader.fieldnames!r}"
            )

        for line_number, row in enumerate(reader, start=2):
            try:
                timestamp = datetime.strptime(row["timestamp"], TIMESTAMP_FORMAT)
                value = Decimal(row["value"])
            except (KeyError, TypeError, ValueError, InvalidOperation) as error:
                raise ValueError(f"Invalid data on CSV line {line_number}: {row!r}") from error

            week_start = (timestamp.date() - timedelta(days=timestamp.weekday())).isoformat()
            totals[week_start] += value
            counts[week_start] += 1

    if not totals:
        raise ValueError(f"No measurements found in {csv_path}")

    result: list[dict[str, str | float]] = []
    for week_start in sorted(totals):
        mean = (totals[week_start] / counts[week_start]).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        result.append(
            {
                "timestamp": f"{week_start} 00:00",
                "week_start": week_start,
                "value": float(mean),
            }
        )

    return result


def write_json(data: list[dict[str, str | float]], output_path: Path) -> None:
    """Atomically replace the output so an interrupted run cannot corrupt it."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None

    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="\n",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as output_file:
            temporary_name = output_file.name
            json.dump(data, output_file, ensure_ascii=False, indent=2)
            output_file.write("\n")

        os.replace(temporary_name, output_path)
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Average PEGELONLINE measurements into Monday-based calendar weeks."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Source CSV path")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output JSON path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    weekly_data = aggregate_weekly(args.input)
    write_json(weekly_data, args.output)
    print(f"Wrote {len(weekly_data):,} weekly averages to {args.output}")


if __name__ == "__main__":
    main()
