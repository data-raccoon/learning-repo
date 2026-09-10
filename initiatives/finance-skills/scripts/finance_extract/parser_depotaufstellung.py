from __future__ import annotations

import argparse
import csv
import os
import re
import tempfile
from decimal import Decimal
from pathlib import Path

from .state import change_kind, file_metadata, load_state, state_row, utc_now, write_state

try:
    import pdfplumber
except ModuleNotFoundError as exc:
    raise SystemExit("pdfplumber fehlt. Installiere requirements.txt, bevor du den Skill ausfuehrst.") from exc


DEFAULT_SOURCE_ROOT = Path(
    r"C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot\Kontoauszüge Quartal & Jahr"
)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-depotaufstellung.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-depotaufstellung.processed.csv"

FIELDS = [
    "statement_type",
    "period",
    "as_of_date",
    "document_date",
    "portfolio",
    "depot_number",
    "reference_number",
    "position_number",
    "category",
    "quantity",
    "quantity_unit",
    "isin",
    "wkn",
    "security_name",
    "price_currency",
    "price",
    "market_value_currency",
    "market_value",
    "custody_type",
    "custody_location",
    "custody_country",
    "blocked_quantity",
    "blocked_reason",
    "blocked_until",
    "depot_value_currency",
    "depot_value",
    "source_file",
]


def german_number(value: str) -> Decimal:
    return Decimal(value.strip().replace(" ", "").replace(".", "").replace(",", "."))


def format_number(value: Decimal | None, places: int | None = None) -> str:
    if value is None:
        return ""
    if places is not None:
        value = value.quantize(Decimal(1).scaleb(-places))
    return format(value, "f")


def iso_date(value: str | None) -> str:
    if not value:
        return ""
    match = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", value)
    return f"{match.group(3)}-{match.group(2)}-{match.group(1)}" if match else ""


def clean_text(value: str) -> str:
    return " ".join(value.replace("\\n", " ").split()).strip()


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)
    return text.replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")


def first_group(pattern: str, text: str) -> str:
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1) if match else ""


def period_key(statement_type: str, as_of_date: str) -> str:
    if not as_of_date:
        return ""
    year, month, _ = (int(part) for part in as_of_date.split("-"))
    if statement_type == "Jahresdepotauszug":
        return str(year)
    return f"{year}-Q{((month - 1) // 3) + 1}"


def report_metadata(text: str) -> dict[str, str] | None:
    as_of_match = re.search(
        r"(?:Depotauszug|MIFID\s+II)\s+per\s+(\d{2}\.\d{2}\.\d{4})", text, re.IGNORECASE
    )
    if not as_of_match:
        return None

    statement_type = "Jahresdepotauszug" if re.search(r"Depotauszug\s+per", text, re.IGNORECASE) else "Quartalsaufstellung"
    dates = re.findall(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
    as_of_date = iso_date(as_of_match.group(1))
    return {
        "statement_type": statement_type,
        "period": period_key(statement_type, as_of_date),
        "as_of_date": as_of_date,
        "document_date": iso_date(dates[0]) if dates else "",
        "portfolio": first_group(r"Portfolio:\s*(\d+)", text),
        "depot_number": first_group(r"Depot-Nr\.:\s*(\d+)", text),
        "reference_number": first_group(r"Referenz-Nr\.:\s*(\d+)", text),
    }


POSITION_START = re.compile(
    r"^St(?:ueck|ück|�ck)\s+(?P<quantity>[\d.]+(?:,[\d]+)?)\s+"
    r"WKN:\s*(?P<wkn>[A-Z0-9]{6})\s+"
    r"(?P<price_currency>[A-Z]{3})\s+(?P<price>[\d.]+(?:,[\d]+)?)\s+"
    r"(?P<market_value>[\d.]+(?:,[\d]+)?)\s+(?P<market_value_currency>[A-Z]{3})\s*$",
    re.MULTILINE,
)


def category_at(text: str, position: int) -> str:
    markers = list(re.finditer(r"^(Aktien und aktien.*|Fonds)\s*$", text, re.IGNORECASE | re.MULTILINE))
    applicable = [marker.group(1).strip() for marker in markers if marker.start() <= position]
    if not applicable:
        return ""
    return "Fonds" if applicable[-1].lower() == "fonds" else "Aktien und aktienähnliche"


def parse_position(
    match: re.Match[str],
    block: str,
    metadata: dict[str, str],
    source_file: str,
    position_number: int,
    category: str,
    depot_value: Decimal,
    depot_value_currency: str,
) -> dict[str, str]:
    isin_match = re.search(r"ISIN:\s*(?P<isin>[A-Z0-9]{12})", block)
    name_match = re.search(r"ISIN:\s*[A-Z0-9]{12}\s*(?P<name>.*?)\s*Verwahrart:", block, re.IGNORECASE | re.DOTALL)
    custody_type_match = re.search(r"Verwahrart:\s*(?P<value>[^\n]+)", block, re.IGNORECASE)
    custody_location_match = re.search(r"Lagerstelle:\s*(?P<value>[^\n]+)", block, re.IGNORECASE)
    custody_country_match = re.search(r"Lagerland:\s*(?P<value>[^\n]+)", block, re.IGNORECASE)
    if not isin_match or not name_match:
        raise ValueError(f"ISIN oder Wertpapiername nicht gefunden in {source_file}, Position {position_number}")

    blocked_quantity: Decimal | None = None
    blocked_reason = ""
    blocked_until = ""
    blocked_match = re.search(
        r"davon gesperrt:.*?\nSt(?:ueck|ück|�ck)\s+(?P<quantity>[\d.,]+)\s+(?P<detail>[^\n]+)",
        block,
        re.IGNORECASE | re.DOTALL,
    )
    if blocked_match:
        blocked_quantity = german_number(blocked_match.group("quantity"))
        blocked_reason = clean_text(blocked_match.group("detail"))
    until_match = re.search(r"befristet bis:\s*(?P<date>\d{2}\.\d{2}\.\d{4})", block, re.IGNORECASE)
    if until_match:
        blocked_until = iso_date(until_match.group("date"))

    return {
        **metadata,
        "position_number": str(position_number),
        "category": category,
        "quantity": format_number(german_number(match.group("quantity"))),
        "quantity_unit": "Stück",
        "isin": isin_match.group("isin"),
        "wkn": match.group("wkn"),
        "security_name": clean_text(name_match.group("name")),
        "price_currency": match.group("price_currency"),
        "price": format_number(german_number(match.group("price")), 8).rstrip("0").rstrip("."),
        "market_value_currency": match.group("market_value_currency"),
        "market_value": format_number(german_number(match.group("market_value")), 2),
        "custody_type": clean_text(custody_type_match.group("value")) if custody_type_match else "",
        "custody_location": clean_text(custody_location_match.group("value")) if custody_location_match else "",
        "custody_country": clean_text(custody_country_match.group("value")) if custody_country_match else "",
        "blocked_quantity": format_number(blocked_quantity) if blocked_quantity is not None else "",
        "blocked_reason": blocked_reason,
        "blocked_until": blocked_until,
        "depot_value_currency": depot_value_currency,
        "depot_value": format_number(depot_value, 2),
        "source_file": source_file,
    }


def parse_statement(path: Path, source_root: Path, text: str | None = None) -> list[dict[str, str]] | None:
    text = pdf_text(path) if text is None else text
    metadata = report_metadata(text)
    if metadata is None:
        return None

    depot_value_match = re.search(r"Depotwert\s+([\d.]+(?:,[\d]+)?)\s+([A-Z]{3})", text, re.IGNORECASE)
    if not depot_value_match:
        raise ValueError(f"Depotwert nicht gefunden: {path}")
    depot_value = german_number(depot_value_match.group(1))
    depot_value_currency = depot_value_match.group(2).upper()
    holdings_text = text[: depot_value_match.start()]
    matches = list(POSITION_START.finditer(holdings_text))
    if not matches:
        raise ValueError(f"Keine Positionen gefunden: {path}")

    source_file = str(path.relative_to(source_root))
    rows: list[dict[str, str]] = []
    for index, match in enumerate(matches, start=1):
        block_end = matches[index].start() if index < len(matches) else len(holdings_text)
        rows.append(
            parse_position(
                match,
                holdings_text[match.start() : block_end],
                metadata,
                source_file,
                index,
                category_at(holdings_text, match.start()),
                depot_value,
                depot_value_currency,
            )
        )
    return rows


def write_csv(output: Path, rows: list[dict[str, str]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            prefix=output.name + ".",
            suffix=".tmp",
            dir=output.parent,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_path, output)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrahiert Smartbroker-Quartals- und Jahres-Depotaufstellungen.")
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_CSV)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_CSV)
    parser.add_argument("--dry-run", action="store_true", help="Nur pruefen und berichten, keine CSV schreiben.")
    args = parser.parse_args()

    if not args.source_root.is_dir():
        raise SystemExit(f"Quellordner nicht gefunden: {args.source_root}")

    rows: list[dict[str, str]] = []
    previous_state = load_state(args.state)
    scan_time = utc_now()
    state_rows: dict[str, dict[str, str]] = {}
    change_counts: dict[str, int] = {"neu": 0, "geÃ¤ndert": 0, "unverÃ¤ndert": 0}
    skipped = 0
    statement_count = 0
    for path in sorted(args.source_root.rglob("*.pdf")):
        metadata = file_metadata(path, args.source_root)
        kind = change_kind(metadata, previous_state.get(metadata["source_file"]))
        change_counts[kind] = change_counts.get(kind, 0) + 1
        parsed_rows = parse_statement(path, args.source_root)
        status = "extracted" if parsed_rows is not None else "ignored"
        state_rows[metadata["source_file"]] = state_row(
            metadata, previous_state.get(metadata["source_file"]), status, scan_time
        )
        if parsed_rows is None:
            skipped += 1
            continue
        statement_count += 1
        rows.extend(parsed_rows)

    for source_file, previous in previous_state.items():
        if source_file not in state_rows:
            state_rows[source_file] = {**previous, "status": "missing"}

    required = ("statement_type", "as_of_date", "isin", "quantity", "market_value", "depot_value")
    missing_core = [row for row in rows if any(not row[field] for field in required)]
    if missing_core:
        raise SystemExit(f"Pflichtfelder fehlen in {len(missing_core)} extrahierten Depotpositionen.")
    rows.sort(key=lambda row: (row["as_of_date"], row["source_file"], int(row["position_number"])))

    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))

    action = "geprueft" if args.dry_run else f"geschrieben nach {args.output}"
    print(
        f"{action}: {statement_count} Aufstellungen, {len(rows)} Depotpositionen, "
        f"{skipped} uebersprungene Nicht-Aufstellungen; "
        f"PDFs: {change_counts.get('neu', 0)} neu, {change_counts.get('geÃ¤ndert', 0)} geaendert, "
        f"{change_counts.get('unverÃ¤ndert', 0)} unveraendert"
    )


if __name__ == "__main__":
    main()
