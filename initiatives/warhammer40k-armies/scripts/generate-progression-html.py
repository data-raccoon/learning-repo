"""Generate a spreadsheet-like HTML progression view from a Warhammer army JSON file."""

from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = SCRIPT_DIR / "army-compositions" / "05-shadow-legion-terminator-support-progression.v1.json"
DEFAULT_OUTPUT = SCRIPT_DIR / "army-compositions" / "progression-05-shadow-legion.html"

ROW_ORDER = {
    "flesh hounds": 10,
    "daemonettes": 20,
    "bloodletters": 30,
    "bloodmaster": 40,
    "fiends": 50,
    "seekers": 60,
    "havocs": 70,
    "exalted flamer": 80,
    "flamers": 90,
    "enhancement: fade to darkness": 100,
    "nurglings": 110,
    "bloodthirster": 120,
    "bloodcrushers": 130,
    "skullmaster": 140,
    "giant chaos spawn": 150,
    "beasts of nurgle": 150,
    "infernal enrapturess": 160,
    "furies": 170,
    "chaos terminator squad": 180,
    "sorcerer in terminator armour": 190,
    "enhancement: mantle of gloom (aura)": 200,
    "enhancement: leaping shadows": 210,
}


def canonical(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", " ", text).strip().casefold()


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def load_collection(composition: dict[str, Any], input_path: Path) -> dict[str, Any]:
    source = composition.get("collection_source")
    if not source:
        return {"collection": []}
    collection_path = Path(str(source))
    if not collection_path.is_absolute():
        collection_path = (input_path.parent / collection_path).resolve()
    if not collection_path.exists():
        return {"collection": []}
    return load_json(collection_path)


def stage_label(option: dict[str, Any], index: int) -> str:
    value = option.get("round")
    if value is not None:
        return str(value)
    return f"Round {index + 3}"


def value_text(value: Any) -> str:
    return html.escape(str(value if value not in (None, "") else ""))


def unit_name(unit: dict[str, Any]) -> str:
    name = str(unit.get("datasheet") or unit.get("name") or "Unnamed unit")
    models = unit.get("models")
    if models not in (None, ""):
        name = f"{name} ({models})"
    if unit.get("unit_number") not in (None, "", 1):
        name = f"{name} · {unit['unit_number']}"
    return name


def unit_key(unit: dict[str, Any]) -> str:
    name = canonical(unit.get("datasheet") or unit.get("name"))
    number = unit.get("unit_number")
    return f"unit:{name}:{number or 1}"


def enhancement_key(enhancement: Any) -> str:
    if isinstance(enhancement, dict):
        name = enhancement.get("name") or "Unnamed enhancement"
    else:
        name = enhancement
    return f"enhancement:{canonical(name)}"


def enhancement_name(enhancement: Any) -> str:
    if isinstance(enhancement, dict):
        return str(enhancement.get("name") or "Unnamed enhancement")
    return str(enhancement)


def enhancement_points(enhancement: Any) -> Any:
    if isinstance(enhancement, dict):
        return enhancement.get("points", 0)
    return 0


def row_title(key: str, record: dict[str, Any], source_item: Any) -> str:
    if key.startswith("enhancement:"):
        return enhancement_name(source_item)
    return unit_name(source_item)


def row_kind(key: str, first_stage: int, title: str) -> str:
    if key.startswith("enhancement:"):
        return "enhancement"
    if first_stage == 0:
        return "core"
    normalized = canonical(title)
    if any(token in normalized for token in ("skullmaster", "bloodmaster", "enrapturess", "sorcerer")):
        return "character"
    if any(token in normalized for token in ("bloodthirster", "bloodcrushers", "giant chaos spawn")):
        return "monster"
    return "addition"


def row_sort_name(row: dict[str, Any]) -> str:
    """Return the base name used by the visual's stable row ordering."""
    if row["kind"] == "enhancement":
        return f"enhancement: {canonical(row['title'])}"
    key = str(row["key"])
    if key.startswith("unit:"):
        return key.split(":", 2)[1]
    return canonical(row["title"])


def row_display_group(row: dict[str, Any]) -> int:
    """Keep painted units first, additions below them, and enhancements last."""
    if row["kind"] == "enhancement":
        return 3
    first_value = row["values"][row["first_stage"]]
    if row["first_stage"] == 0 and first_value and first_value.get("status") == "painted":
        return 0
    if row["first_stage"] == 0:
        return 1
    return 2


def row_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    """Sort additions by the progression round in which they first appear."""
    group = row_display_group(row)
    progression_order = row["first_stage"] if group == 2 else 0
    return (
        group,
        progression_order,
        ROW_ORDER.get(row_sort_name(row), 1000),
        row["first_stage"],
        canonical(row["title"]),
    )


def collection_entries(collection: dict[str, Any], name: str) -> list[dict[str, Any]]:
    wanted = canonical(name)
    return [
        entry
        for entry in collection.get("collection", [])
        if isinstance(entry, dict) and canonical(entry.get("name")) == wanted
    ]


def collection_status(
    unit: dict[str, Any], collection: dict[str, Any], occurrence: int
) -> str:
    name = str(unit.get("datasheet") or unit.get("name") or "")
    entries = collection_entries(collection, name)
    if unit.get("repurposed_from"):
        alternatives = [
            part.strip()
            for part in str(unit["repurposed_from"]).split(" or ")
            if part.strip()
        ]
        entries = [
            entry
            for alternative in alternatives
            for entry in collection_entries(collection, alternative)
            if int(entry.get("models_owned", 0) or 0) > 0
        ]
    if not entries:
        return "paint-needed"
    entry = entries[min(max(occurrence - 1, 0), len(entries) - 1)]
    return "painted" if canonical(entry.get("status")) == "painted" else "paint-needed"


def build_rows(
    options: list[dict[str, Any]],
    composition: dict[str, Any],
    collection: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    purchases = {
        canonical(item.get("unit")): canonical(item.get("stage"))
        for item in composition.get("planned_purchases", [])
        if isinstance(item, dict) and item.get("unit")
    }
    for stage_index, option in enumerate(options):
        items: list[tuple[str, Any, Any, str]] = []
        stage_occurrences: dict[str, int] = {}
        for unit in option.get("units", []):
            if not isinstance(unit, dict):
                continue
            key = unit_key(unit)
            name = canonical(unit.get("datasheet") or unit.get("name"))
            stage_occurrences[name] = stage_occurrences.get(name, 0) + 1
            occurrence = int(unit.get("unit_number") or stage_occurrences[name])
            status = collection_status(unit, collection, occurrence)
            if purchases.get(canonical(unit.get("datasheet") or unit.get("name"))) == canonical(option.get("id")):
                status = "purchase-paint-needed"
            items.append((key, unit, unit.get("points", ""), status))
        for enhancement in option.get("enhancements", []) or []:
            items.append((enhancement_key(enhancement), enhancement, enhancement_points(enhancement), "neutral"))

        for key, source_item, points, status in items:
            row = rows.setdefault(
                key,
                {
                    "key": key,
                    "title": row_title(key, option, source_item),
                    "first_stage": stage_index,
                    "values": [None] * len(options),
                    "status": status,
                },
            )
            row["values"][stage_index] = {
                "title": row_title(key, option, source_item),
                "points": points,
                "status": status,
            }

    for row in rows.values():
        row["kind"] = row_kind(row["key"], row["first_stage"], row["title"])
        if row["kind"] != "enhancement":
            for index in range(row["first_stage"] + 1, len(options)):
                if row["values"][index] is not None:
                    row["values"][index]["status"] = "painted"

    return sorted(
        rows.values(),
        key=row_sort_key,
    )


def cell_markup(value: dict[str, Any] | None, kind: str, column: str) -> str:
    if value is None:
        return f'<td class="empty {column}"></td>'
    title = value_text(value["title"])
    if column == "points":
        content = value_text(value["points"])
    else:
        content = title
    return f'<td class="{kind} {value_text(value.get("status", "neutral"))} {column}">{content}</td>'


def render_html(composition: dict[str, Any], input_path: Path) -> str:
    options = composition.get("options")
    if not isinstance(options, list) or not options:
        raise ValueError(f"{input_path.name}: expected a non-empty options array")
    if not all(isinstance(option, dict) for option in options):
        raise ValueError(f"{input_path.name}: every option must be an object")

    collection = load_collection(composition, input_path)
    rows = build_rows(options, composition, collection)
    title = composition.get("name") or input_path.stem
    faction = composition.get("army_faction") or ""
    detachment = composition.get("detachment") or ""

    header_rounds = "".join(
        f'<th class="round-label">{value_text(stage_label(option, index))}</th>'
        f'<th class="limit-label">{value_text(option.get("points_limit", ""))}</th>'
        for index, option in enumerate(options)
    )
    header_columns = "".join('<th class="name-heading">Name</th><th class="points-heading">Points</th>' for _ in options)
    total_cells = "".join(
        f'<td class="total-label">Total</td><td class="total-points">{value_text(option.get("points", ""))}</td>'
        for option in options
    )
    body_rows = []
    for row in rows:
        cells = "".join(
            cell_markup(row["values"][index], row["kind"], column)
            for index in range(len(options))
            for column in ("name", "points")
        )
        body_rows.append(f'<tr class="{row["kind"]}-row">{cells}</tr>')

    notes = []
    for option in options:
        note = option.get("notes")
        if note:
            notes.append(f'<li><strong>{value_text(option.get("points_limit", ""))} points:</strong> {value_text(note)}</li>')
    notes_markup = f'<section class="notes"><h2>Stage notes</h2><ul>{"".join(notes)}</ul></section>' if notes else ""

    return f'''<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(str(title))}</title>
  <style>
    :root {{ color-scheme: light; font-family: Arial, Helvetica, sans-serif; }}
    body {{ margin: 0; padding: 24px; color: #17202a; background: #f5f6f7; }}
    main {{ max-width: 1800px; margin: 0 auto; }}
    h1 {{ margin: 0 0 6px; font-size: 1.55rem; }}
    .meta {{ margin: 0 0 18px; color: #52606d; }}
    .table-wrap {{ overflow-x: auto; background: white; border: 1px solid #b8bec5; box-shadow: 0 2px 8px #00000012; }}
    table {{ width: 100%; min-width: 980px; border-collapse: collapse; table-layout: fixed; }}
    th, td {{ border: 1px solid #c9cdd1; padding: 6px 8px; height: 25px; box-sizing: border-box; }}
    th {{ background: #f7f7f7; text-align: left; font-size: .9rem; }}
    thead th {{ position: sticky; top: 0; z-index: 2; }}
    .round-label {{ font-weight: 700; color: #101820; text-align: left; }}
    .limit-label, .points-heading, .points, .total-points {{ text-align: right; }}
    .name-heading, .points-heading {{ font-weight: 700; }}
    .total-label, .total-points {{ font-weight: 700; background: #fff; }}
    .total-points {{ color: #34495e; }}
    .empty {{ background: #fff; }}
    .core {{ background: #d9ead3; }}
    .addition {{ background: #fff2cc; }}
    .character {{ background: #f9cb9c; }}
    .monster {{ background: #ead1dc; }}
    .enhancement {{ background: #d9d9d9; }}
    .painted {{ background: #d9ead3; }}
    .paint-needed {{ background: #fff2cc; }}
    .purchase-paint-needed {{ background: #f9cb9c; }}
    .neutral {{ background: #f3f4f6; }}
    .legend {{ display: flex; flex-wrap: wrap; gap: 10px 18px; margin: 16px 0 0; color: #34495e; font-size: .9rem; }}
    .legend span {{ display: inline-flex; align-items: center; gap: 6px; }}
    .swatch {{ width: 14px; height: 14px; border: 1px solid #9aa1a8; display: inline-block; }}
    .notes {{ margin-top: 20px; padding: 14px 18px; background: white; border: 1px solid #d3d7da; }}
    .notes h2 {{ margin: 0 0 8px; font-size: 1rem; }}
    .notes ul {{ margin: 0; padding-left: 20px; }}
    .notes li + li {{ margin-top: 5px; }}
    footer {{ margin-top: 16px; color: #697681; font-size: .8rem; }}
  </style>
</head>
<body>
<main>
  <h1>{html.escape(str(title))}</h1>
  <p class="meta">{html.escape(str(faction))} · {html.escape(str(detachment))} · Generated from {html.escape(input_path.name)}</p>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>{header_rounds}</tr>
        <tr>{header_columns}</tr>
        <tr>{total_cells}</tr>
      </thead>
      <tbody>{"".join(body_rows)}</tbody>
    </table>
  </div>
  <div class="legend">
    <strong>Legende:</strong>
    <span><i class="swatch painted"></i> Grün: bereits bemalt</span>
    <span><i class="swatch paint-needed"></i> Gelb: muss für diese Runde bemalt werden</span>
    <span><i class="swatch purchase-paint-needed"></i> Orange: muss für diese Runde gekauft und bemalt werden</span>
    <span><i class="swatch neutral"></i> Grau: Enhancement / ohne Modell</span>
  </div>
  {notes_markup}
  <footer>Source JSON: {html.escape(str(input_path))}</footer>
</main>
</body>
</html>
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Progression JSON input")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="HTML output path")
    args = parser.parse_args()

    composition = load_json(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_html(composition, args.input), encoding="utf-8")
    print(f"Wrote HTML progression to {args.output}")


if __name__ == "__main__":
    main()
