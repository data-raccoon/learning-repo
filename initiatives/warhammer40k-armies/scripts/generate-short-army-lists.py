"""Generate compact, human-readable army lists from composition JSON files."""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_COMPOSITION_DIR = SCRIPT_DIR / "army-compositions"
DEFAULT_POINTS_DIR = SCRIPT_DIR / "points"
DEFAULT_OUTPUT = DEFAULT_COMPOSITION_DIR / "short-form-army-lists.md"


def canonical(value: Any) -> str:
    """Return a forgiving key for names and factions."""
    text = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", " ", text).strip().casefold()


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def build_points_lookup(points_data: dict[str, Any]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    lookup: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for entry in points_data.get("units", []):
        name = entry.get("name")
        if not name:
            continue
        faction = canonical(entry.get("faction"))
        lookup[(faction, canonical(name))] = entry.get("tiers", [])
    return lookup


def load_points_directory(points_dir: Path) -> dict[str, Any]:
    """Load faction/legacy point tables into one lookup input."""
    units: list[dict[str, Any]] = []
    for path in sorted(points_dir.glob("*.json")):
        data = load_json(path)
        entries = data.get("units", [])
        if not isinstance(entries, list):
            raise ValueError(f"{path} must contain a units array")
        units.extend(entries)
    if not units:
        raise ValueError(f"No public points tables found in {points_dir}")
    return {"units": units}


def resolve_points(
    unit: dict[str, Any],
    ordinal: int,
    points_lookup: dict[tuple[str, str], list[dict[str, Any]]],
    source: Path,
    faction_fallback: Any = None,
) -> int:
    if unit.get("points") is not None:
        return int(unit["points"])

    name = unit.get("datasheet") or unit.get("name")
    faction = canonical(unit.get("faction") or faction_fallback)
    tiers = points_lookup.get((faction, canonical(name)))
    if tiers is None:
        raise ValueError(
            f"{source.name}: no points entry for {unit.get('faction')!r} / {name!r}"
        )

    models = str(unit.get("models", "")).strip()
    for tier in tiers:
        lower = int(tier.get("unit_from", 1))
        upper_value = tier.get("unit_to")
        upper = int(upper_value) if upper_value is not None else 10**9
        if lower <= ordinal <= upper:
            model_points = tier.get("models", {})
            if isinstance(model_points, dict):
                if models in model_points:
                    return int(model_points[models])
                try:
                    numeric_models = str(int(float(models)))
                except ValueError:
                    numeric_models = models
                if numeric_models in model_points:
                    return int(model_points[numeric_models])
            elif models in model_points:
                return int(tier["points"])

    raise ValueError(
        f"{source.name}: no points tier for {name!r}, occurrence {ordinal}, "
        f"models {models!r}"
    )


def expand_composition(composition: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    """Expand a multi-stage army-options document."""
    options = composition.get("options")
    if not isinstance(options, list):
        raise ValueError(f"{source.name}: expected a multi-stage options array")

    expanded: list[dict[str, Any]] = []
    for option in options:
        record = dict(option)
        for field in ("army_faction", "faction", "detachment"):
            if field not in record and field in composition:
                record[field] = composition[field]
        record["_source"] = source.name
        record["_parent_name"] = composition.get("name")
        expanded.append(record)
    return expanded


def normalized_units(
    record: dict[str, Any],
    source: Path,
    points_lookup: dict[tuple[str, str], list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], int]:
    entries: list[dict[str, Any]] = []
    occurrences: dict[tuple[str, str], int] = {}
    unit_names: dict[str, str] = {}
    source_units = [unit for unit in record.get("units", []) if isinstance(unit, dict)]
    for unit in source_units:
        if unit.get("id"):
            unit_names[canonical(unit["id"])] = str(
                unit.get("datasheet") or unit.get("name")
            )

    for unit in source_units:
        name = unit.get("datasheet") or unit.get("name")
        faction = canonical(unit.get("faction") or record.get("army_faction"))
        occurrence_key = (faction, canonical(name))
        occurrences[occurrence_key] = occurrences.get(occurrence_key, 0) + 1
        points = resolve_points(
            unit,
            occurrences[occurrence_key],
            points_lookup,
            source,
            record.get("army_faction"),
        )

        attached_to = unit.get("attached_to")
        if attached_to:
            attached_to = unit_names.get(canonical(attached_to), attached_to)
        entries.append(
            {
                "name": name,
                "models": str(unit.get("models", "")).strip(),
                "allegiance": unit.get("allegiance"),
                "attached_to": attached_to,
                "legends": bool(unit.get("legends")),
                "points": points,
                "display": unit.get("display") if isinstance(unit.get("display"), dict) else {},
                "source_index": len(entries),
            }
        )

    return entries, sum(item["points"] for item in entries)


def markdown_cell(value: Any) -> str:
    return str(value if value not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")


def format_unit_row(unit: dict[str, Any]) -> str:
    tags = "Legends" if unit.get("legends") else "—"
    return (
        f"| {markdown_cell(unit['name'])} | {markdown_cell(unit['models'])} | "
        f"{markdown_cell(unit.get('allegiance'))} | "
        f"{markdown_cell(unit.get('attached_to'))} | {tags} | {unit['points']} pts |"
    )


def format_enhancement_row(
    enhancement: Any,
    record: dict[str, Any],
) -> str:
    if isinstance(enhancement, dict):
        name = enhancement.get("name", "Unnamed enhancement")
        points = enhancement.get("points", 0)
        bearer = enhancement.get("bearer_id")
        if bearer:
            for unit in record.get("units", []):
                if isinstance(unit, dict) and canonical(unit.get("id")) == canonical(bearer):
                    bearer = unit.get("datasheet") or unit.get("name")
                    break
    else:
        name = enhancement
        points = 0
        bearer = None
    bearer_text = f"Bearer: {bearer}" if bearer else "—"
    return (
        f"| Enhancement: {markdown_cell(name)} | — | — | "
        f"{markdown_cell(bearer_text)} | Enhancement | {points} pts |"
    )


def enhancement_bearer_key(enhancement: Any) -> str | None:
    """Return the normalized bearer reference for an enhancement."""
    if not isinstance(enhancement, dict):
        return None
    bearer = enhancement.get("bearer_id") or enhancement.get("bearer")
    return canonical(bearer) if bearer else None


def unit_keys(unit: dict[str, Any]) -> set[str]:
    """Return normalized identifiers that can identify a unit bearer."""
    keys = {canonical(unit.get("datasheet") or unit.get("name"))}
    if unit.get("id"):
        keys.add(canonical(unit["id"]))
    return {key for key in keys if key}


def display_number(display: Any, key: str, default: int) -> int:
    """Read an optional integer display-order field without breaking old data."""
    if not isinstance(display, dict):
        return default
    value = display.get(key)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def unit_display_key(unit: dict[str, Any]) -> tuple[int, int, int, int, int]:
    """Sort future metadata-aware units while preserving legacy source order."""
    display = unit.get("display") or {}
    source_index = int(unit.get("source_index", 0))
    return (
        display_number(display, "detachment_order", 0),
        display_number(display, "group_order", 999),
        display_number(display, "package_order", source_index),
        display_number(display, "member_order", source_index),
        source_index,
    )


def find_warlord(record: dict[str, Any]) -> str:
    if record.get("warlord"):
        return str(record["warlord"])
    for unit in record.get("units", []):
        if isinstance(unit, dict) and unit.get("role") == "Warlord":
            return str(unit.get("datasheet") or unit.get("name"))
    return "Not specified"


def list_title(record: dict[str, Any]) -> str:
    name = record.get("name") or record.get("_parent_name") or "Army list"
    game_size = record.get("game_size")
    if game_size:
        return f"{name} ({game_size})"
    limit = record.get("points_limit")
    if limit:
        return f"{name} ({limit} pts)"
    return str(name)


def list_limit(record: dict[str, Any]) -> int | None:
    value = record.get("points_limit") or record.get("game_size")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        match = re.search(r"\d+", value)
        if match:
            return int(match.group())
    return None


def render_list(
    record: dict[str, Any],
    source: Path,
    points_lookup: dict[tuple[str, str], list[dict[str, Any]]],
) -> str:
    units, calculated_total = normalized_units(record, source, points_lookup)
    units.sort(key=unit_display_key)
    enhancements = record.get("enhancements") or []
    enhancement_total = sum(
        int(item.get("points", 0)) if isinstance(item, dict) else 0
        for item in enhancements
    )
    calculated_total += enhancement_total
    declared_total = record.get("points")
    if declared_total is None:
        declared_total = record.get("expected_points")
    declared_total = int(declared_total) if declared_total is not None else None
    limit = list_limit(record)

    lines = [
        f"## {list_title(record)}",
        f"Source: {source.name}",
        f"Faction: {record.get('army_faction') or record.get('faction') or 'Not specified'}",
    ]
    if record.get("detachment"):
        lines.append(f"Detachment: {record['detachment']}")
    lines.append(f"Warlord: {find_warlord(record)}")
    lines.extend(
        [
            "",
            "| Unit | Models | Allegiance | Attached to | Tags | Points |",
            "| --- | ---: | --- | --- | --- | ---: |",
        ]
    )
    enhancements_by_unit: dict[str, list[Any]] = {}
    unattached_enhancements: list[Any] = []
    for enhancement in enhancements:
        bearer_key = enhancement_bearer_key(enhancement)
        bearer_unit = next(
            (unit for unit in record.get("units", []) if isinstance(unit, dict) and bearer_key in unit_keys(unit)),
            None,
        ) if bearer_key else None
        if bearer_unit is None:
            unattached_enhancements.append(enhancement)
            continue
        bearer_name = str(bearer_unit.get("datasheet") or bearer_unit.get("name"))
        enhancements_by_unit.setdefault(canonical(bearer_name), []).append(enhancement)

    for unit in units:
        lines.append(format_unit_row(unit))
        for enhancement in enhancements_by_unit.get(canonical(unit["name"]), []):
            lines.append(format_enhancement_row(enhancement, record))

    if unattached_enhancements:
        lines.extend(
            format_enhancement_row(enhancement, record)
            for enhancement in unattached_enhancements
        )

    lines.append("")
    lines.append(f"Calculated total: {calculated_total} pts")
    if declared_total is not None:
        marker = "" if declared_total == calculated_total else " [MISMATCH]"
        lines.append(f"Declared total: {declared_total} pts{marker}")
    if limit is not None:
        lines.append(f"Target: {limit} pts")

    notes = (
        record.get("notes")
        or record.get("validation_notes")
        or record.get("design_notes")
        or []
    )
    if isinstance(notes, str):
        notes = [notes]
    if notes:
        lines.append("")
        lines.append("Notes:")
        lines.extend(f"- {note}" for note in notes)
    return "\n".join(lines)


def generate(
    composition_dir: Path,
    points_dir: Path,
    output_file: Path,
) -> int:
    points_lookup = build_points_lookup(load_points_directory(points_dir))
    rendered: list[str] = []
    list_count = 0
    records: list[tuple[tuple[Any, ...], Path, dict[str, Any]]] = []

    for source in sorted(composition_dir.glob("*.json")):
        composition = load_json(source)
        for record in expand_composition(composition, source):
            limit = list_limit(record) or 10**9
            option_id = str(record.get("id", ""))
            filename_match = re.match(r"^(\d+)-", source.name)
            if filename_match:
                sort_key = (0, int(filename_match.group(1)), limit, option_id)
            else:
                sort_key = (1, 0, limit, source.name)
            records.append(
                (
                    sort_key,
                    source,
                    record,
                )
            )

    records.sort(key=lambda item: item[0])
    for _, source, record in records:
        rendered.append(render_list(record, source, points_lookup))
        list_count += 1

    header = [
        "# Short-form Warhammer 40,000 Army Lists",
        "<!-- Generated from every JSON file in the army-compositions directory. -->",
        "",
    ]
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text("\n\n".join(header + rendered) + "\n", encoding="utf-8")
    return list_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_COMPOSITION_DIR)
    parser.add_argument("--points-dir", type=Path, default=DEFAULT_POINTS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    count = generate(args.input_dir, args.points_dir, args.output)
    print(f"Wrote {count} short-form army lists to {args.output}")


if __name__ == "__main__":
    main()
