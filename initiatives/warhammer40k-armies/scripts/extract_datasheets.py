"""Extract compact and machine-readable data from saved 40k.app datasheets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Tag


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_COMPACT = ROOT / "source-datasheets" / "warhammer40k-datasheets.compact.txt"
SUPPLEMENTAL_COSTS = ROOT / "points" / "chaos-daemons-legacy.json"


def classes(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)] if value else []


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def safe(value: str) -> str:
    """Keep compact records single-line and reserve | for field separators."""
    return clean(value).replace("|", "/").replace("\n", " ")


def title_text(tag: Tag) -> str:
    return clean(tag.get_text(" ", strip=True))


def has_class_suffix(value: Any, suffix: str) -> bool:
    return any(item.endswith(suffix) for item in classes(value))


def has_class_part(value: Any, part: str) -> bool:
    return any(part in item for item in classes(value))


def section(soup: BeautifulSoup, name: str) -> tuple[Tag | None, Tag | None]:
    for node in soup.find_all(class_=lambda value: has_class_suffix(value, "__header__title")):
        if title_text(node) != name:
            continue
        header = node.parent
        container = header.parent
        content = header.find_next_sibling()
        return container, content
    return None, None


def direct_text_without(tag: Tag, excluded: Tag | None) -> str:
    if excluded is not None:
        excluded.extract()
    return clean(tag.get_text(" ", strip=True))


def parse_models(container: Tag | None, header: Tag | None) -> list[dict[str, Any]]:
    if container is None or header is None:
        return []
    labels_box = header.find(class_=lambda value: has_class_part(value, "__characteristics"))
    labels = [clean(item.get_text(" ", strip=True)) for item in labels_box.find_all(recursive=False)] if labels_box else []
    rows = container.find_all(class_=lambda value: has_class_suffix(value, "__model"))
    result = []
    for row in rows:
        name_node = row.find(class_=lambda value: has_class_part(value, "__model__name"))
        if name_node is None:
            continue
        base_node = name_node.find(class_=lambda value: has_class_part(value, "__baseSize"))
        base_size = clean(base_node.get_text(" ", strip=True)) if base_node else None
        name = direct_text_without(name_node, base_node)
        notes_node = row.find(class_=lambda value: has_class_part(value, "__model__notes"))
        chars_node = row.find(class_=lambda value: has_class_part(value, "__model__characteristics"))
        values = [clean(item.get_text(" ", strip=True)) for item in chars_node.find_all(recursive=False)] if chars_node else []
        item: dict[str, Any] = {"name": name}
        if base_size:
            item["base_size"] = base_size
        if notes_node:
            item["notes"] = clean(notes_node.get_text(" ", strip=True))
        item["characteristics"] = dict(zip(labels, values))
        result.append(item)
    return result


def parse_weapons(container: Tag | None, header: Tag | None, weapon_type: str) -> list[dict[str, Any]]:
    if container is None or header is None:
        return []
    profile_header = header.find(class_=lambda value: has_class_part(value, "__weapons__profile"))
    labels = [clean(item.get_text(" ", strip=True)) for item in profile_header.find_all(recursive=False)] if profile_header else []
    rows = container.find_all(class_=lambda value: has_class_suffix(value, "__weapon"))
    result = []
    for row in rows:
        name_node = row.find(class_=lambda value: has_class_part(value, "__weapon__name"))
        profile_node = row.find(class_=lambda value: has_class_part(value, "__weapon__profile"))
        if name_node is None or profile_node is None:
            continue
        values = [clean(item.get_text(" ", strip=True)) for item in profile_node.find_all(recursive=False)]
        keywords = [clean(item.get_text(" ", strip=True)) for item in row.find_all(class_=lambda value: has_class_part(value, "__keyword__text"))]
        item: dict[str, Any] = {"type": weapon_type, "name": title_text(name_node)}
        item["profile"] = dict(zip(labels, values))
        if keywords:
            item["keywords"] = keywords
        result.append(item)
    return result


def parse_keywords(content: Tag | None) -> list[str]:
    if content is None:
        return []
    return [clean(node.get_text(" ", strip=True)) for node in content.find_all(class_=lambda value: has_class_part(value, "__keyword__text"))]


def parse_costs(content: Tag | None) -> list[dict[str, Any]]:
    if content is None:
        return []
    result = []
    rows = content.find_all(class_=lambda value: has_class_suffix(value, "__cost"))
    for row in rows:
        text = clean(row.get_text(" ", strip=True))
        match = re.search(r"([+-]?\d+)\s*pts", text, re.IGNORECASE)
        if not match:
            continue
        number = int(match.group(1))
        label = clean(text[: match.start()]).rstrip("+").strip()
        item: dict[str, Any] = {"label": label}
        if "3rd+" in label or "additional" in label.lower():
            item["points_delta"] = number
        else:
            item["points"] = number
        result.append(item)
    return result


def parse_abilities(content: Tag | None) -> list[dict[str, str]]:
    if content is None:
        return []
    result = []
    rows = content.find_all(class_=lambda value: has_class_suffix(value, "__ability"))
    for row in rows:
        name_node = row.find(class_=lambda value: has_class_part(value, "__ability__name"))
        name = title_text(name_node) if name_node else ""
        children = row.find_all(recursive=False)
        if name_node and children and children[0] is name_node:
            body = " ".join(clean(child.get_text(" ", strip=True)) for child in children[1:])
        else:
            body = clean(row.get_text(" ", strip=True))
        item: dict[str, str] = {"name": name, "text": body}
        result.append(item)
    return result


KNOWN_SECTIONS = {
    "Models",
    "Ranged weapons",
    "Melee weapons",
    "Keywords",
    "Costs",
    "Unit composition",
    "Wargear options",
    "Wargear",
    "Core abilities",
    "Faction abilities",
    "Unit abilities",
}


def parse_file(path: Path) -> dict[str, Any]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    name = title_text(soup.find("h1")) if soup.find("h1") else path.stem
    page_title = title_text(soup.title) if soup.title else ""
    faction = ""
    if " | " in page_title:
        left = page_title.split(" | ", 1)[0]
        if " – " in left:
            _, faction = left.split(" – ", 1)
    models_box, _ = section(soup, "Models")
    models_header = models_box.find(class_=lambda value: has_class_suffix(value, "__header")) if models_box else None
    ranged_box, ranged_content = section(soup, "Ranged weapons")
    melee_box, melee_content = section(soup, "Melee weapons")
    ranged_header = ranged_box.find(class_=lambda value: has_class_suffix(value, "__header")) if ranged_box else None
    melee_header = melee_box.find(class_=lambda value: has_class_suffix(value, "__header")) if melee_box else None
    _, keyword_content = section(soup, "Keywords")
    _, costs_content = section(soup, "Costs")

    data: dict[str, Any] = {
        "name": name,
        "faction": faction,
        "source": path.relative_to(ROOT).as_posix(),
        "models": parse_models(models_box, models_header),
        "weapons": parse_weapons(ranged_content.parent if ranged_content else ranged_box, ranged_header, "ranged")
        + parse_weapons(melee_content.parent if melee_content else melee_box, melee_header, "melee"),
        "keywords": parse_keywords(keyword_content),
        "costs": parse_costs(costs_content),
    }
    for key, section_name in (("unit_composition", "Unit composition"), ("wargear_options", "Wargear options"), ("wargear", "Wargear")):
        _, content = section(soup, section_name)
        if content:
            data[key] = clean(content.get_text(" ", strip=True))
    for key, section_name in (("core_abilities", "Core abilities"), ("faction_abilities", "Faction abilities"), ("unit_abilities", "Unit abilities")):
        _, content = section(soup, section_name)
        if section_name in {"Core abilities", "Faction abilities"}:
            data[key] = parse_keywords(content)
        else:
            data[key] = parse_abilities(content)

    extras = []
    for node in soup.find_all(class_=lambda value: has_class_suffix(value, "__header__title")):
        section_name = title_text(node)
        if section_name in KNOWN_SECTIONS:
            continue
        container = node.parent.parent
        content = node.parent.find_next_sibling()
        extras.append({"name": section_name, "text": clean(content.get_text(" ", strip=True)) if content else ""})
    if extras:
        data["extra_sections"] = extras
    return data


def compact_cost(cost: dict[str, Any]) -> str:
    label = re.sub(r"\s+", "", cost["label"])
    if "points" in cost:
        return f"{label}:{cost['points']}"
    return f"{label}:{cost['points_delta']:+d}"


def compact_record(data: dict[str, Any]) -> str:
    fields = [f"N={safe(data['name'])}", f"F={safe(data['faction'])}"]
    models = []
    for model in data["models"]:
        chars = ";".join(f"{k}{v}" for k, v in model.get("characteristics", {}).items())
        extra = []
        if model.get("base_size"):
            extra.append(f"B{model['base_size']}")
        if model.get("notes"):
            extra.append(safe(model["notes"]))
        models.append(f"{safe(model['name'])}[{';'.join(extra + ([chars] if chars else []))}]")
    if models:
        fields.append("M=" + ",".join(models))
    weapons = []
    for weapon in data["weapons"]:
        profile = ",".join(weapon.get("profile", {}).values())
        keywords = f";{','.join(weapon['keywords'])}" if weapon.get("keywords") else ""
        weapons.append(f"{safe(weapon['name'])}[{weapon['type'][0].upper()};{profile}{keywords}]")
    if weapons:
        fields.append("W=" + ",".join(weapons))
    if data["keywords"]:
        fields.append("K=" + ",".join(safe(item) for item in data["keywords"]))
    if data["costs"]:
        fields.append("P=" + ";".join(compact_cost(item) for item in data["costs"]))
    for key, label in (("unit_composition", "C"), ("wargear_options", "O"), ("wargear", "G")):
        if data.get(key):
            fields.append(f"{label}={safe(data[key])}")
    abilities = []
    for key, label in (("core_abilities", "core"), ("faction_abilities", "fac")):
        if data.get(key):
            abilities.append(label + ":" + ",".join(safe(item) for item in data[key]))
    if data.get("unit_abilities"):
        abilities.append("unit:" + ";".join(f"{safe(item['name'])}:{safe(item['text'])}" for item in data["unit_abilities"]))
    if abilities:
        fields.append("A=" + "|".join(abilities).replace("|", "/"))
    if data.get("extra_sections"):
        fields.append("X=" + ";".join(f"{safe(item['name'])}:{safe(item['text'])}" for item in data["extra_sections"]))
    return "|".join(fields)


def main() -> None:
    files = sorted(ROOT.glob("source-datasheets/*.html"), key=lambda item: item.name.casefold())
    records = [parse_file(path) for path in files]
    records.sort(key=lambda item: (item["faction"].casefold(), item["name"].casefold()))

    supplement = json.loads(SUPPLEMENTAL_COSTS.read_text(encoding="utf-8-sig"))
    supplemental_units = supplement.get("units", [])
    html_keys = {(record["faction"], record["name"]) for record in records}
    duplicate_keys = [
        (unit["faction"], unit["name"])
        for unit in supplemental_units
        if (unit["faction"], unit["name"]) in html_keys
    ]
    if duplicate_keys:
        raise ValueError(f"Supplemental points duplicate HTML datasheets: {duplicate_keys}")

    supplemental_names = {unit["name"] for unit in supplemental_units}
    supplemental_compact = []
    if OUTPUT_COMPACT.exists():
        for line in OUTPUT_COMPACT.read_text(encoding="utf-8").splitlines():
            if line.startswith("N=") and line.split("|", 1)[0][2:] in supplemental_names:
                supplemental_compact.append(line)

    compact = [
        "# 40k.app HTML snapshot; compact datasheet extraction",
        "# Fields: N=name F=faction M=models W=weapons K=keywords P=costs C=composition O=wargear options G=wargear A=abilities X=special sections",
        "# Cost labels use model count; 3rd+ values are point deltas.",
    ] + [compact_record(record) for record in records] + supplemental_compact
    OUTPUT_COMPACT.write_text("\n".join(compact) + "\n", encoding="utf-8")

    print(f"Extracted {len(records)} HTML datasheets and preserved {len(supplemental_compact)} PDF supplemental records")
    print(f"Wrote {OUTPUT_COMPACT}")


if __name__ == "__main__":
    main()
