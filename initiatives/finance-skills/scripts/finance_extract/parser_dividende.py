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
    raise SystemExit("pdfplumber fehlt. Installiere requirements.txt, bevor du den Skill ausführst.") from exc


DEFAULT_SOURCE_ROOT = Path(r"C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-dividende.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-dividende.processed.csv"

FIELDS = [
    "event_type",
    "document_date",
    "ex_date",
    "payment_date",
    "payment_period_from",
    "payment_period_to",
    "isin",
    "wkn",
    "security_name",
    "quantity",
    "dividend_currency",
    "dividend_per_share",
    "dividend_per_share_unit",
    "conversion_from_currency",
    "conversion_to_currency",
    "conversion_rate",
    "gross_amount_original_currency",
    "gross_amount_original",
    "gross_amount_eur",
    "capital_gains_tax",
    "solidarity_surcharge",
    "church_tax",
    "foreign_withholding_tax",
    "foreign_tax_credit_change",
    "reclaimable_foreign_tax",
    "taxable_amount_gross",
    "taxable_amount_net",
    "settlement_currency",
    "settlement_amount",
    "value_date",
    "account",
    "depot_number",
    "transaction_number",
    "reference_number",
    "source_file",
]

NUMBER = r"[\d.]+(?:,[\d]+)?"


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
        text = "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)
    return text.replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")


def first_group(pattern: str, text: str, flags: int = re.IGNORECASE | re.DOTALL) -> str:
    match = re.search(pattern, text, flags)
    return match.group(1).strip() if match else ""


def amount_after_label(label: str, text: str) -> str:
    match = re.search(rf"^[ \t]*{label}\s+[A-Z]{{3}}\s+({NUMBER})", text, re.IGNORECASE | re.MULTILINE)
    return format_number(german_number(match.group(1))) if match else ""


def amount_lines_after_label(label: str, text: str) -> list[tuple[str, Decimal]]:
    return [
        (match.group(1).upper(), german_number(match.group(2)))
        for match in re.finditer(rf"{label}\s+([A-Z]{{3}})\s+({NUMBER})", text, re.IGNORECASE)
    ]


def table_amounts(label: str, text: str) -> list[Decimal]:
    line = next((line for line in text.splitlines() if re.search(label, line, re.IGNORECASE)), "")
    return [german_number(value) for value in re.findall(rf"EUR\s+({NUMBER})", line, re.IGNORECASE)]


def parse_dividend(path: Path, source_root: Path, text: str | None = None) -> dict[str, str] | None:
    text = pdf_text(path) if text is None else text
    if not re.search(r"Dividendenabrechnung", text, re.IGNORECASE):
        return None

    isin_match = re.search(
        r"Nominale\s+ISIN:\s*(?P<isin>[A-Z0-9]{12})\s+WKN:\s*(?P<wkn>[A-Z0-9]{6})",
        text,
        re.IGNORECASE,
    )
    holding_match = re.search(
        rf"STK\s+(?P<quantity>{NUMBER})\s+(?P<name>.+?)\s+"
        rf"(?P<currency>[A-Z]{{3}})\s+(?P<rate>{NUMBER})\s+p\.STK",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if not isin_match or not holding_match:
        raise ValueError(f"ISIN, WKN, Stückzahl oder Dividendensatz nicht gefunden: {path}")

    document_dates = re.findall(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
    period_match = re.search(
        r"Zahlungszeitraum:\s*(\d{2}\.\d{2}\.\d{4})\s*[-–]\s*(\d{2}\.\d{2}\.\d{4})",
        text,
        re.IGNORECASE,
    )
    conversion_match = re.search(
        rf"Umrechnungskurs:\s*([A-Z]{{3}})/([A-Z]{{3}})\s+({NUMBER})",
        text,
        re.IGNORECASE,
    )
    gross_amounts = amount_lines_after_label(r"Bruttobetrag", text)
    if not gross_amounts:
        raise ValueError(f"Bruttobetrag nicht gefunden: {path}")

    gross_original = next(
        ((currency, amount) for currency, amount in gross_amounts if currency != "EUR"),
        gross_amounts[0],
    )
    gross_eur = next((amount for currency, amount in gross_amounts if currency == "EUR"), None)
    settlement_match = re.search(
        rf"Zu\s+Gunsten\s+Konto\s+(\d+)\s+Valuta:\s*(\d{{2}}\.\d{{2}}\.\d{{4}})\s+"
        rf"([A-Z]{{3}})\s+({NUMBER})",
        text,
        re.IGNORECASE,
    )
    if not settlement_match:
        raise ValueError(f"Abrechnungsbetrag nicht gefunden: {path}")

    tax_credit = table_amounts(r"angerechnete\s+QueSt\.", text)
    reclaimable = amount_after_label(r"r(?:ü|u)ckforderbarer\s+Steuerbetrag", text)
    taxable_match = re.search(
        rf"(?:inländische|ausländische)\s+Dividende\s+EUR\s+({NUMBER})\s+EUR\s+({NUMBER})",
        text,
        re.IGNORECASE,
    )

    payment_date = iso_date(first_group(r"Zahltag:\s*(\d{2}\.\d{2}\.\d{4})", text))
    if not payment_date:
        payment_date = iso_date(settlement_match.group(2))

    return {
        "event_type": "Dividende",
        "document_date": iso_date(document_dates[0]) if document_dates else "",
        "ex_date": iso_date(first_group(r"Ex-Tag:\s*(\d{2}\.\d{2}\.\d{4})", text)),
        "payment_date": payment_date,
        "payment_period_from": iso_date(period_match.group(1)) if period_match else "",
        "payment_period_to": iso_date(period_match.group(2)) if period_match else "",
        "isin": isin_match.group("isin").upper(),
        "wkn": isin_match.group("wkn").upper(),
        "security_name": " ".join(holding_match.group("name").split()),
        "quantity": format_number(german_number(holding_match.group("quantity"))),
        "dividend_currency": holding_match.group("currency").upper(),
        "dividend_per_share": format_number(german_number(holding_match.group("rate")), 8).rstrip("0").rstrip("."),
        "dividend_per_share_unit": "p.STK",
        "conversion_from_currency": conversion_match.group(1).upper() if conversion_match else "",
        "conversion_to_currency": conversion_match.group(2).upper() if conversion_match else "",
        "conversion_rate": format_number(german_number(conversion_match.group(3)), 8) if conversion_match else "",
        "gross_amount_original_currency": gross_original[0],
        "gross_amount_original": format_number(gross_original[1], 2),
        "gross_amount_eur": format_number(gross_eur, 2) if gross_eur is not None else "",
        "capital_gains_tax": amount_after_label(r"Kapitalertragsteuer", text),
        "solidarity_surcharge": amount_after_label(r"Solidarit(?:ä|a)tszuschlag", text),
        "church_tax": amount_after_label(r"Kirchensteuer", text),
        "foreign_withholding_tax": amount_after_label(r"(?:[A-Z]{2,3}-)?Quellensteuer(?!-Anrechnung)", text),
        "foreign_tax_credit_change": format_number(tax_credit[1], 2) if len(tax_credit) >= 2 else "",
        "reclaimable_foreign_tax": reclaimable,
        "taxable_amount_gross": format_number(german_number(taxable_match.group(1)), 2) if taxable_match else "",
        "taxable_amount_net": format_number(german_number(taxable_match.group(2)), 2) if taxable_match else "",
        "settlement_currency": settlement_match.group(3).upper(),
        "settlement_amount": format_number(german_number(settlement_match.group(4)), 2),
        "value_date": iso_date(settlement_match.group(2)),
        "account": settlement_match.group(1),
        "depot_number": first_group(r"Depot-Nr\.:\s*(\d+)", text),
        "transaction_number": first_group(r"Vorgangs-Nr\.:\s*(\d+)", text),
        "reference_number": first_group(r"Referenz-Nr\.:\s*(\d+)", text),
        "source_file": str(path.relative_to(source_root)),
    }


def candidate_paths(source_root: Path) -> list[Path]:
    return sorted(
        path
        for path in source_root.rglob("*.pdf")
        if "mitteilungen" in path.parent.name.lower()
        or path.parent.name.lower().endswith("abrechnungen")
        or "wertpapier-ereignis" in path.name.lower()
    )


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
    parser = argparse.ArgumentParser(description="Extrahiert Smartbroker-Dividendenabrechnungen aus PDFs.")
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_CSV)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_CSV)
    parser.add_argument("--dry-run", action="store_true", help="Nur prüfen und berichten, keine CSV schreiben.")
    args = parser.parse_args()

    if not args.source_root.is_dir():
        raise SystemExit(f"Quellordner nicht gefunden: {args.source_root}")

    rows: list[dict[str, str]] = []
    previous_state = load_state(args.state)
    scan_time = utc_now()
    state_rows: dict[str, dict[str, str]] = {}
    change_counts: dict[str, int] = {}
    skipped = 0
    errors: list[str] = []

    for path in candidate_paths(args.source_root):
        metadata = file_metadata(path, args.source_root)
        kind = change_kind(metadata, previous_state.get(metadata["source_file"]))
        change_counts[kind] = change_counts.get(kind, 0) + 1
        try:
            row = parse_dividend(path, args.source_root)
        except ValueError as exc:
            errors.append(str(exc))
            row = None
            status = "error"
        else:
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

    required = ("event_type", "payment_date", "isin", "quantity", "gross_amount_eur", "settlement_amount")
    missing_core = [row for row in rows if any(not row[field] for field in required)]
    if missing_core:
        raise SystemExit(f"Pflichtfelder fehlen in {len(missing_core)} extrahierten Dividenden.")
    rows.sort(key=lambda row: (row["payment_date"], row["source_file"]))

    if errors:
        error_text = "\n".join(errors)
        raise SystemExit(f"{len(errors)} Dividendendokumente konnten nicht verarbeitet werden:\n{error_text}")

    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))

    action = "geprüft" if args.dry_run else f"geschrieben nach {args.output}"
    foreign_count = sum(bool(row["foreign_withholding_tax"]) for row in rows)
    refund_count = sum(bool(row["reclaimable_foreign_tax"]) for row in rows)
    print(
        f"{action}: {len(rows)} Dividenden, {foreign_count} mit Quellensteuer, "
        f"{refund_count} mit rückforderbarem Steuerbetrag, {skipped} übersprungene Nicht-Dividenden; "
        f"PDFs: {change_counts.get('neu', 0)} neu, {sum(value for key, value in change_counts.items() if key != 'neu')} bereits bekannt"
    )


if __name__ == "__main__":
    main()
