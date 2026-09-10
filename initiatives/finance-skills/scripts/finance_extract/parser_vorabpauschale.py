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
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-vorabpauschale.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-vorabpauschale.processed.csv"
NUMBER = r"[\d.]+(?:,[\d]+)?"

FIELDS = [
    "event_type",
    "tax_year",
    "document_date",
    "ex_date",
    "payment_date",
    "payment_period_from",
    "payment_period_to",
    "isin",
    "wkn",
    "security_name",
    "quantity",
    "pre_partial_exemption_amount",
    "taxable_amount_gross",
    "taxable_amount_net",
    "capital_gains_tax",
    "solidarity_surcharge",
    "church_tax",
    "settlement_currency",
    "settlement_amount",
    "value_date",
    "account",
    "depot_number",
    "transaction_number",
    "reference_number",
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
        text = "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)
    return text.replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")


def first_group(pattern: str, text: str) -> str:
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def amount_after_label(label: str, text: str) -> str:
    match = re.search(rf"^[ \t]*{label}\s+[A-Z]{{3}}\s+({NUMBER})", text, re.IGNORECASE | re.MULTILINE)
    return format_number(german_number(match.group(1)), 2) if match else ""


def parse_vorabpauschale(path: Path, source_root: Path, text: str | None = None) -> dict[str, str] | None:
    text = pdf_text(path) if text is None else text
    if not re.search(r"^Vorabpauschale\s*$", text, re.IGNORECASE | re.MULTILINE):
        return None

    isin_match = re.search(
        r"Nominale\s+ISIN:\s*(?P<isin>[A-Z0-9]{12})\s+WKN:\s*(?P<wkn>[A-Z0-9]{6})",
        text,
        re.IGNORECASE,
    )
    holding_match = re.search(
        rf"STK\s+(?P<quantity>{NUMBER})\s+(?P<name>.+?)(?=\n(?:Zahlungszeitraum|Zahltag|Kapitalertragsteuer|$))",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if not isin_match or not holding_match:
        raise ValueError(f"ISIN, WKN, Stückzahl oder Fondsname nicht gefunden: {path}")

    normalized = " ".join(text.split())
    before_match = re.search(
        rf"Vorabpauschale\s+Aktienfonds\s+vor\s+Teilfreistellung\s+ab\s+\w+\s+EUR\s+({NUMBER})\s+EUR\s+({NUMBER})",
        normalized,
        re.IGNORECASE,
    )
    after_match = re.search(
        rf"Vorabpauschale\s+Aktienfonds\s+nach\s+Teilfreistellung\s+ab\s+\w+\s+EUR\s+({NUMBER})\s+EUR\s+({NUMBER})",
        normalized,
        re.IGNORECASE,
    )
    settlement_match = re.search(
        rf"Zu\s+(?:Lasten|Gunsten)\s+Konto\s+(\d+)\s+Valuta:\s*(\d{{2}}\.\d{{2}}\.\d{{4}})\s+"
        rf"([A-Z]{{3}})\s+({NUMBER})",
        text,
        re.IGNORECASE,
    )
    if not after_match:
        raise ValueError(f"Vorabpauschale nicht vollständig gefunden: {path}")

    dates = re.findall(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
    period_match = re.search(
        r"Zahlungszeitraum:\s*(\d{2}\.\d{2}\.\d{4})\s*[-–]\s*(\d{2}\.\d{2}\.\d{4})",
        text,
        re.IGNORECASE,
    )
    payment_date = iso_date(first_group(r"Zahltag:\s*(\d{2}\.\d{2}\.\d{4})", text))
    if not payment_date and settlement_match:
        payment_date = iso_date(settlement_match.group(2))
    if not payment_date:
        raise ValueError(f"Zahlungsdatum nicht gefunden: {path}")

    return {
        "event_type": "Vorabpauschale",
        "tax_year": payment_date[:4],
        "document_date": iso_date(dates[0]) if dates else "",
        "ex_date": iso_date(first_group(r"Ex-Tag:\s*(\d{2}\.\d{2}\.\d{4})", text)),
        "payment_date": payment_date,
        "payment_period_from": iso_date(period_match.group(1)) if period_match else "",
        "payment_period_to": iso_date(period_match.group(2)) if period_match else "",
        "isin": isin_match.group("isin").upper(),
        "wkn": isin_match.group("wkn").upper(),
        "security_name": " ".join(holding_match.group("name").split()),
        "quantity": format_number(german_number(holding_match.group("quantity"))),
        "pre_partial_exemption_amount": format_number(german_number(before_match.group(1)), 2)
        if before_match
        else "",
        "taxable_amount_gross": format_number(german_number(after_match.group(1)), 2),
        "taxable_amount_net": format_number(german_number(after_match.group(2)), 2),
        "capital_gains_tax": amount_after_label(r"Kapitalertragsteuer", text),
        "solidarity_surcharge": amount_after_label(r"Solidarit(?:ä|a)tszuschlag", text),
        "church_tax": amount_after_label(r"Kirchensteuer", text),
        "settlement_currency": settlement_match.group(3).upper() if settlement_match else "EUR",
        "settlement_amount": format_number(german_number(settlement_match.group(4)), 2) if settlement_match else "0.00",
        "value_date": iso_date(settlement_match.group(2)) if settlement_match else payment_date,
        "account": settlement_match.group(1) if settlement_match else "",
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
        or "wertpapier-ereignis" in path.name.lower()
    )


def write_csv(output: Path, rows: list[dict[str, str]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8-sig", newline="", prefix=output.name + ".", suffix=".tmp", dir=output.parent, delete=False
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
    parser = argparse.ArgumentParser(description="Extrahiert Smartbroker-Vorabpauschalen aus PDFs.")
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
            row = parse_vorabpauschale(path, args.source_root)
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
        else:
            rows.append(row)

    for source_file, previous in previous_state.items():
        if source_file not in state_rows:
            state_rows[source_file] = {**previous, "status": "missing"}
    missing = [row for row in rows if any(not row[field] for field in ("payment_date", "isin", "quantity", "taxable_amount_gross", "settlement_amount"))]
    if missing:
        raise SystemExit(f"Pflichtfelder fehlen in {len(missing)} Vorabpauschalen.")
    if errors:
        raise SystemExit(f"{len(errors)} Vorabpauschalen konnten nicht verarbeitet werden:\n" + "\n".join(errors))
    rows.sort(key=lambda row: (row["payment_date"], row["source_file"]))
    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))
    action = "geprüft" if args.dry_run else f"geschrieben nach {args.output}"
    print(f"{action}: {len(rows)} Vorabpauschalen, {skipped} übersprungene Nicht-Vorabpauschalen; PDFs: {sum(change_counts.values())}")


if __name__ == "__main__":
    main()
