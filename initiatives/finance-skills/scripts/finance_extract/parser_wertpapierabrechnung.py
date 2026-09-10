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
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-wertpapierkauf.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-wertpapierkauf.processed.csv"

FIELDS = [
    "transaction_type",
    "order_date",
    "execution_date",
    "value_date",
    "isin",
    "wkn",
    "security_name",
    "quantity",
    "price_currency",
    "price",
    "course_value_currency",
    "course_value",
    "fees_currency",
    "fees_total",
    "settlement_currency",
    "settlement_amount",
    "account",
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


def match(pattern: str, text: str, flags: int = re.MULTILINE) -> re.Match[str] | None:
    return re.search(pattern, text, flags)


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)


def parse_settlement(path: Path, source_root: Path, text: str | None = None) -> dict[str, str] | None:
    text = pdf_text(path) if text is None else text
    title = match(r"Wertpapierabrechnung:\s*(Kauf|Verkauf)", text, re.IGNORECASE)
    if not title:
        return None

    isin_match = match(r"ISIN:\s*([A-Z0-9]{12})", text)
    wkn_match = match(r"WKN:\s*([A-Z0-9]{6})", text)
    quantity_match = match(r"^\s*STK\s+([\d.]+(?:,\d+)?)\b", text)
    if not isin_match or not quantity_match:
        raise ValueError(f"ISIN oder Stückzahl nicht gefunden: {path}")

    quantity_text = quantity_match.group(1)
    quantity = german_number(quantity_text)
    execution_date = ""
    price_currency = ""
    price = None
    execution_match = match(
        rf"^\s*STK\s+{re.escape(quantity_text)}\s+([A-Z]{{3}})\s+([\d.]+,\d+)\s+\S+\s+(\d{{2}}\.\d{{2}}\.\d{{4}})",
        text,
    )
    if execution_match:
        price_currency = execution_match.group(1)
        price = german_number(execution_match.group(2))
        execution_date = iso_date(execution_match.group(3))

    order_match = match(r"Auftragsdatum:\s*(\d{2}\.\d{2}\.\d{4})", text)
    settlement_match = match(
        r"Zu\s+(Lasten|Gunsten)\s+Konto\s+(\d+)\s+Valuta:\s*(\d{2}\.\d{2}\.\d{4})\s+([A-Z]{3})\s+([\d.]+,\d{2})",
        text,
    )
    if not settlement_match:
        settlement_match = match(
            r"Zu\s+(Lasten|Gunsten)\s+Konto\s+(\d+).*?Valuta:\s*(\d{2}\.\d{2}\.\d{4})\s+([A-Z]{3})\s+([\d.]+,\d{2})",
            text,
            re.DOTALL,
        )

    course_match = match(r"^\s*Kurswert\s+([A-Z]{3})\s+([\d.]+,\d{2})\s*$", text)
    fees: list[Decimal] = []
    for line in text.splitlines():
        if "Provision" in line:
            fee_match = re.search(r"\b([A-Z]{3})\s+([\d.]+,\d{2})\s*$", line.strip())
            if fee_match:
                fees.append(german_number(fee_match.group(2)))

    settlement_currency = settlement_match.group(4) if settlement_match else ""
    return {
        "transaction_type": title.group(1).capitalize(),
        "order_date": iso_date(order_match.group(1)) if order_match else "",
        "execution_date": execution_date,
        "value_date": iso_date(settlement_match.group(3)) if settlement_match else "",
        "isin": isin_match.group(1),
        "wkn": wkn_match.group(1) if wkn_match else "",
        "security_name": "",
        "quantity": format_number(quantity),
        "price_currency": price_currency,
        "price": format_number(price, 6),
        "course_value_currency": course_match.group(1) if course_match else settlement_currency,
        "course_value": format_number(german_number(course_match.group(2)), 2) if course_match else "",
        "fees_currency": settlement_currency or price_currency,
        "fees_total": format_number(sum(fees, Decimal(0)), 2),
        "settlement_currency": settlement_currency,
        "settlement_amount": format_number(german_number(settlement_match.group(5)), 2) if settlement_match else "",
        "account": settlement_match.group(2) if settlement_match else "",
        "likely_existing_in_portfolio": "",
        "source_file": str(path.relative_to(source_root)),
    }


def portfolio_data(portfolio_xml: Path) -> tuple[set[tuple[str, str, Decimal]], dict[str, str]]:
    root = ET.parse(portfolio_xml).getroot()
    securities_node = root.find("securities")
    securities = list(securities_node) if securities_node is not None else []
    isin_by_index = {index + 1: node.findtext("isin", "") for index, node in enumerate(securities)}
    names = {node.findtext("isin", ""): node.findtext("name", "") for node in securities}

    existing: set[tuple[str, str, Decimal]] = set()
    for transaction in root.iter("portfolio-transaction"):
        security = transaction.find("security")
        shares = transaction.findtext("shares")
        date = transaction.findtext("date", "")[:10]
        if security is None or not shares or not date:
            continue
        reference = security.attrib.get("reference", "")
        index_match = re.search(r"security(?:\[(\d+)\])?$", reference)
        index = int(index_match.group(1) or 1) if index_match else 0
        isin = isin_by_index.get(index, "")
        if isin:
            existing.add((isin, date, abs(Decimal(shares) / Decimal(100000000))))
    return existing, names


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
    parser = argparse.ArgumentParser(description="Extrahiert Smartbroker-Wertpapierabrechnungen für Portfolio Performance.")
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
    for path in sorted(args.source_root.rglob("*.pdf")):
        if not path.parent.name.lower().endswith("abrechnungen"):
            continue
        metadata = file_metadata(path, args.source_root)
        change_counts[change_kind(metadata, previous_state.get(metadata["source_file"]))] += 1
        row = parse_settlement(path, args.source_root)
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

    existing, names = portfolio_data(args.portfolio_xml)
    for row in rows:
        row["security_name"] = names.get(row["isin"], "")
        key = (row["isin"], row["execution_date"], Decimal(row["quantity"]))
        row["likely_existing_in_portfolio"] = "JA" if key in existing else "NEIN"

    missing_core = [row for row in rows if any(not row[field] for field in ("isin", "quantity", "execution_date", "settlement_amount"))]
    if missing_core:
        raise SystemExit(f"Pflichtfelder fehlen in {len(missing_core)} extrahierten Buchungen.")

    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))

    buys = sum(row["transaction_type"] == "Kauf" for row in rows)
    sells = sum(row["transaction_type"] == "Verkauf" for row in rows)
    existing_count = sum(row["likely_existing_in_portfolio"] == "JA" for row in rows)
    action = "geprüft" if args.dry_run else f"geschrieben nach {args.output}"
    print(
        f"{action}: {len(rows)} Buchungen ({buys} Käufe, {sells} Verkäufe), "
        f"{skipped} übersprungene Nicht-Abrechnungen, {existing_count} vermutlich vorhandene Buchungen; "
        f"PDFs: {change_counts['neu']} neu, {change_counts['geändert']} geändert, "
        f"{change_counts['unverändert']} unverändert"
    )


if __name__ == "__main__":
    main()
