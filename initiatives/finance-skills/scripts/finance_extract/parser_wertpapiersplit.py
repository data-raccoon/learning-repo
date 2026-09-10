from __future__ import annotations

import argparse
import csv
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

from .state import change_kind, file_metadata, load_state, state_row, utc_now, write_state

try:
    import pdfplumber
except ModuleNotFoundError as exc:
    raise SystemExit("pdfplumber fehlt. Installiere requirements.txt, bevor du den Skill ausführst.") from exc


DEFAULT_SOURCE_ROOT = Path(r"C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot")
DEFAULT_PORTFOLIO_XML = Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-wertpapiersplit.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-wertpapiersplit.processed.csv"

FIELDS = [
    "event_type",
    "event_date",
    "isin",
    "wkn",
    "security_name",
    "old_quantity",
    "new_quantity",
    "ratio_from",
    "ratio_to",
    "quantity_multiplier",
    "conversion_from_currency",
    "conversion_to_currency",
    "conversion_rate",
    "depot_number",
    "transaction_number",
    "reference_number",
    "likely_existing_in_portfolio",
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


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)


def split_section(text: str, label: str) -> re.Match[str] | None:
    return re.search(
        rf"{label}\s+(?:aus|in)\s+Depot\s+(?P<depot>\d+)\s+per\s+(?P<date>\d{{2}}\.\d{{2}}\.\d{{4}})"
        rf".*?Nominale ISIN:\s*(?P<isin>[A-Z0-9]{{12}})\s+WKN:\s*(?P<wkn>[A-Z0-9]{{6}})"
        rf"\s+STK\s+(?P<quantity>[\d.,]+)\s+(?P<name>[^\r\n]+)",
        text,
        re.IGNORECASE | re.DOTALL,
    )


def parse_split(path: Path, source_root: Path, text: str | None = None) -> dict[str, str] | None:
    text = pdf_text(path) if text is None else text
    if not re.search(r"Buchungsanzeige\s+Split", text, re.IGNORECASE | re.DOTALL):
        return None

    outbooking = split_section(text, "Ausbuchung")
    inbooking = split_section(text, "Einbuchung")
    ratio_match = re.search(r"Verhältnis:\s*([\d.,]+)\s*:\s*([\d.,]+)", text, re.IGNORECASE)
    conversion_match = re.search(
        r"Umrechnungskurs:\s*([A-Z]{3})/([A-Z]{3})\s+([\d.,]+)", text, re.IGNORECASE
    )
    transaction_match = re.search(r"Vorgangs-Nr\.:\s*(\d+)", text)
    reference_match = re.search(r"Referenz-Nr\.:\s*(\d+)", text)

    if not outbooking or not inbooking or not ratio_match:
        raise ValueError(f"Split-Felder nicht vollständig gefunden: {path}")
    if outbooking.group("isin") != inbooking.group("isin"):
        raise ValueError(f"ISIN der Aus- und Einbuchung stimmt nicht überein: {path}")

    old_quantity = german_number(outbooking.group("quantity"))
    new_quantity = german_number(inbooking.group("quantity"))
    ratio_from = german_number(ratio_match.group(1))
    ratio_to = german_number(ratio_match.group(2))
    if ratio_from <= 0 or ratio_to <= 0:
        raise ValueError(f"Ungültiges Split-Verhältnis: {path}")
    expected_quantity = old_quantity * ratio_to / ratio_from
    if expected_quantity != new_quantity:
        raise ValueError(
            f"Split-Verhältnis passt nicht zu den Stückzahlen in {path}: "
            f"erwartet {expected_quantity}, gefunden {new_quantity}"
        )

    return {
        "event_type": "Split",
        "event_date": iso_date(outbooking.group("date")),
        "isin": outbooking.group("isin"),
        "wkn": outbooking.group("wkn"),
        "security_name": outbooking.group("name").strip(),
        "old_quantity": format_number(old_quantity),
        "new_quantity": format_number(new_quantity),
        "ratio_from": format_number(ratio_from),
        "ratio_to": format_number(ratio_to),
        "quantity_multiplier": format_number(ratio_to / ratio_from, 12).rstrip("0").rstrip("."),
        "conversion_from_currency": conversion_match.group(1).upper() if conversion_match else "",
        "conversion_to_currency": conversion_match.group(2).upper() if conversion_match else "",
        "conversion_rate": (
            format_number(german_number(conversion_match.group(3)), 7) if conversion_match else ""
        ),
        "depot_number": outbooking.group("depot"),
        "transaction_number": transaction_match.group(1) if transaction_match else "",
        "reference_number": reference_match.group(1) if reference_match else "",
        "likely_existing_in_portfolio": "",
        "source_file": str(path.relative_to(source_root)),
    }


def portfolio_split_events(portfolio_xml: Path) -> set[tuple[str, str, Decimal, Decimal]]:
    root = ET.parse(portfolio_xml).getroot()
    securities_node = root.find("securities")
    events: set[tuple[str, str, Decimal, Decimal]] = set()
    for security in list(securities_node) if securities_node is not None else []:
        isin = security.findtext("isin", "")
        if not isin:
            continue
        for event in security.findall("./events/event"):
            if event.findtext("type", "") != "STOCK_SPLIT":
                continue
            date = event.findtext("date", "")[:10]
            details = event.findtext("details", "")
            ratio = re.fullmatch(r"\s*([\d.,]+)\s*:\s*([\d.,]+)\s*", details)
            if not date or not ratio:
                continue
            events.add((isin, date, german_number(ratio.group(1)), german_number(ratio.group(2))))
    return events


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


def candidate_paths(source_root: Path) -> list[Path]:
    return sorted(
        path
        for path in source_root.rglob("*.pdf")
        if "wertpapier-ereignis" in path.name.lower()
        or path.parent.name.lower() == "kapitalmaßnahmen"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrahiert Smartbroker-Wertpapier-Splits aus PDFs.")
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--portfolio-xml", type=Path, default=DEFAULT_PORTFOLIO_XML)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_CSV)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_CSV)
    parser.add_argument("--dry-run", action="store_true", help="Nur prüfen und berichten, keine CSV schreiben.")
    args = parser.parse_args()

    if not args.source_root.is_dir():
        raise SystemExit(f"Quellordner nicht gefunden: {args.source_root}")
    if not args.portfolio_xml.is_file():
        raise SystemExit(f"Portfolio-XML nicht gefunden: {args.portfolio_xml}")

    rows: list[dict[str, str]] = []
    previous_state = load_state(args.state)
    scan_time = utc_now()
    state_rows: dict[str, dict[str, str]] = {}
    change_counts = {"neu": 0, "geändert": 0, "unverändert": 0}
    skipped = 0
    for path in candidate_paths(args.source_root):
        metadata = file_metadata(path, args.source_root)
        change_counts[change_kind(metadata, previous_state.get(metadata["source_file"]))] += 1
        row = parse_split(path, args.source_root)
        status = "extracted" if row is not None else "ignored"
        state_rows[metadata["source_file"]] = state_row(
            metadata, previous_state.get(metadata["source_file"]), status, scan_time
        )
        if row is None:
            skipped += 1
            continue
        rows.append(row)

    for source_file, previous in previous_state.items():
        if source_file not in state_rows:
            state_rows[source_file] = {**previous, "status": "missing"}

    existing = portfolio_split_events(args.portfolio_xml)
    for row in rows:
        key = (
            row["isin"],
            row["event_date"],
            Decimal(row["ratio_to"]),
            Decimal(row["ratio_from"]),
        )
        row["likely_existing_in_portfolio"] = "JA" if key in existing else "NEIN"

    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))

    action = "geprüft" if args.dry_run else f"geschrieben nach {args.output}"
    existing_count = sum(row["likely_existing_in_portfolio"] == "JA" for row in rows)
    print(
        f"{action}: {len(rows)} Splits, {skipped} übersprungene Nicht-Split-Dokumente, "
        f"{existing_count} bereits im Portfolio hinterlegt; "
        f"PDFs: {change_counts['neu']} neu, {change_counts['geändert']} geändert, "
        f"{change_counts['unverändert']} unverändert"
    )


if __name__ == "__main__":
    main()
