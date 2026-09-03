"""Calculate points for the multi-stage army composition."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
POINTS_DIR = ROOT / "points"
COMPOSITIONS_DIR = ROOT / "army-compositions"


def load_points() -> dict[str, Any]:
    """Load and combine the faction/legacy public points tables."""
    units: list[dict[str, Any]] = []
    for path in sorted(POINTS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        entries = data.get("units", [])
        if not isinstance(entries, list):
            raise ValueError(f"Expected a units array in {path.name!r}")
        units.extend(entries)
    if not units:
        raise ValueError(f"No public points tables found in {POINTS_DIR}")
    return {"unit_count": len(units), "units": units}


def find_rule(points: dict[str, Any], faction: str, name: str) -> dict[str, Any]:
    for unit in points["units"]:
        if unit["faction"] == faction and unit["name"] == name:
            return unit
    raise KeyError(f"No points rule for {faction} / {name}")


def infer_faction(points: dict[str, Any], name: str, fallback: str | None) -> str:
    matches = {unit["faction"] for unit in points["units"] if unit["name"] == name}
    if fallback in matches:
        return str(fallback)
    if len(matches) == 1:
        return next(iter(matches))
    raise KeyError(f"No unique faction for {name!r}")


def cost_for_unit(rule: dict[str, Any], models: int, ordinal: int) -> int:
    for tier in rule["tiers"]:
        upper = tier["unit_to"]
        if ordinal >= tier["unit_from"] and (upper is None or ordinal <= upper):
            try:
                return int(tier["models"][str(models)])
            except KeyError as exc:
                raise ValueError(f"No {models}-model cost for {rule['name']}") from exc
    raise ValueError(f"No ordinal tier for unit #{ordinal} of {rule['name']}")


def calculate_option(points: dict[str, Any], option: dict[str, Any]) -> int:
    """Calculate one progression stage from the normalized public points table."""
    seen: defaultdict[tuple[str, str], int] = defaultdict(int)
    total = 0
    for row in option.get("units", []):
        name = str(row.get("datasheet") or row.get("name"))
        faction = row.get("faction") or infer_faction(
            points, name, option.get("army_faction")
        )
        seen[(faction, name)] += 1
        rule = find_rule(points, faction, name)
        total += cost_for_unit(rule, int(row["models"]), seen[(faction, name)])

    total += sum(int(item["points"]) for item in option.get("enhancements", []) or [])
    return total


def load_progression(path: Path) -> dict[str, Any]:
    composition = json.loads(path.read_text(encoding="utf-8"))
    if composition.get("schema") != "warhammer40k-army-options.v1":
        raise ValueError(f"Expected multi-stage army options in {path.name!r}")
    if not isinstance(composition.get("options"), list):
        raise ValueError(f"Expected an options array in {path.name!r}")
    return composition


def main() -> None:
    points = load_points()
    print(f"Loaded {points['unit_count']} public unit point entries")
    for path in sorted(COMPOSITIONS_DIR.glob("*.json")):
        progression = load_progression(path)
        for option in progression["options"]:
            total = calculate_option(points, option)
            declared = option.get("points")
            declared_text = f"; declared={declared}" if declared is not None else ""
            print(
                f"CALCULATED: {option.get('name', option.get('id', 'stage'))} "
                f"— {total} pts{declared_text} ({path.name})"
            )


if __name__ == "__main__":
    main()
