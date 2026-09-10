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
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-verkaufsgewinn.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-verkaufsgewinn.processed.csv"
NUMBER = r"[\d.]+(?:,[\d]+)?"

FIELDS = [
    "event_type",
    "tax_year",
    "document_date",
    "execution_date",
    "value_date",
    "isin",
    "wkn",
    "security_name",
    "quantity",
    "gain_bucket",
    "taxable_gain_gross",
    "taxable_gain_net",
    "acquisition_cost_total",
    "sale_proceeds_total",
    "lot_count",
    "capital_gains_tax",
    "solidarity_surcharge",
    "fees_total",
    "settlement_currency",
    "settlement_amount",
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
        return "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)


def first_group(pattern: str, text: str) -> str:
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def amount_after_label(label: str, text: str) -> str:
    value = first_group(rf"{label}\s+(?:[A-Z]{{3}}\s+)?({NUMBER})", text)
    return format_number(german_number(value), 2) if value else ""


def parse_sale(path: Path, source_root: Path, text: str | None = None) -> dict[str, str] | None:
    text = pdf_text(path) if text is None else text
    if not re.search(r"Wertpapierabrechnung:\s*Verkauf", text, re.IGNORECASE):
        return None

    isin_match = re.search(
        r"Nominale\s+ISIN:\s*(?P<isin>[A-Z0-9]{12})\s+WKN:\s*(?P<wkn>[A-Z0-9]{6})",
        text,
        re.IGNORECASE,
    )
    holding_match = re.search(
        rf"STK\s+(?P<quantity>{NUMBER})\s+(?P<name>.+?)\s+(?:[A-Z]{{3}})\s+{NUMBER}",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if not isin_match or not holding_match:
        raise ValueError(f"ISIN, WKN, Stückzahl oder Wertpapiername nicht gefunden: {path}")

    normalized = " ".join(text.split())
    gain_match = re.search(
        rf"Gewinn\s*/\s*Verlust\s+aus\s+(?P<label>.+?)\s+EUR\s+(?P<gross>{NUMBER})\s+EUR\s+(?P<net>{NUMBER})",
        normalized,
        re.IGNORECASE,
    )
    basis_match = re.search(
        rf"Bemessungsgrundlage\s+zur\s+KESt\s*\([^)]*\)\s+EUR\s+(?P<gross>{NUMBER})\s+EUR\s+(?P<net>{NUMBER})",
        normalized,
        re.IGNORECASE,
    )
    settlement_match = re.search(
        rf"Zu\s+Gunsten\s+Konto\s+(\d+)\s+Valuta:\s*(\d{{2}}\.\d{{2}}\.\d{{4}})\s+([A-Z]{{3}})\s+({NUMBER})",
        text,
        re.IGNORECASE,
    )
    execution_date = iso_date(first_group(r"Details zur Ausführung:.*?datum\s+[^\n]*?\s+(\d{2}\.\d{2}\.\d{4})", text))
    if not execution_date:
        execution_date = iso_date(first_group(r"Auftragsdatum:\s*(\d{2}\.\d{2}\.\d{4})", text))
    if not gain_match or not settlement_match or not execution_date:
        raise ValueError(f"Steuerlicher Veräußerungsgewinn oder Abrechnung fehlt: {path}")

    lot_pattern = re.compile(
        rf"WP-Einlief\.\s+(?:mit|ohne)\s+AK\s+\d+\s+\d{{2}}\.\d{{2}}\.\d{{4}}\s+STK\s+{NUMBER}\s+"
        rf"(?P<cost>{NUMBER})\s+(?P<proceeds>{NUMBER})\s+(?P<gain>-?{NUMBER})",
        re.IGNORECASE,
    )
    lots = list(lot_pattern.finditer(normalized))
    acquisition_cost_total = sum((german_number(match.group("cost")) for match in lots), Decimal(0))
    sale_proceeds_total = sum((german_number(match.group("proceeds")) for match in lots), Decimal(0))
    lot_gain_total = sum((german_number(match.group("gain")) for match in lots), Decimal(0))
    taxable_gain = german_number(gain_match.group("gross"))
    if lots and lot_gain_total != taxable_gain:
        raise ValueError(
            f"Lot-Gewinne stimmen nicht mit dem Gesamtgewinn überein in {path}: "
            f"Lots {lot_gain_total}, Gesamt {taxable_gain}"
        )

    label = gain_match.group("label").lower()
    if "aktien" in label:
        gain_bucket = "aktienveräußerung"
    elif "fonds" in label or "investment" in label:
        gain_bucket = "investmentfonds"
    else:
        gain_bucket = "sonstige_kapitalerträge"

    fees = [
        german_number(match.group(1))
        for match in re.finditer(rf"Provision\s+\w+\s+[A-Z]{{3}}\s+({NUMBER})", text, re.IGNORECASE)
    ]
    document_dates = re.findall(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
    return {
        "event_type": "Verkaufsgewinn",
        "tax_year": execution_date[:4],
        "document_date": iso_date(document_dates[0]) if document_dates else "",
        "execution_date": execution_date,
        "value_date": iso_date(settlement_match.group(2)),
        "isin": isin_match.group("isin").upper(),
        "wkn": isin_match.group("wkn").upper(),
        "security_name": " ".join(holding_match.group("name").split()),
        "quantity": format_number(german_number(holding_match.group("quantity"))),
        "gain_bucket": gain_bucket,
        "taxable_gain_gross": format_number(taxable_gain, 2),
        "taxable_gain_net": format_number(german_number(gain_match.group("net")), 2),
        "acquisition_cost_total": format_number(acquisition_cost_total, 2) if lots else "",
        "sale_proceeds_total": format_number(sale_proceeds_total, 2) if lots else "",
        "lot_count": str(len(lots)),
        "capital_gains_tax": amount_after_label(r"Kapitalertragsteuer", text),
        "solidarity_surcharge": amount_after_label(r"Solidarit(?:ä|a)tszuschlag", text),
        "fees_total": format_number(sum(fees, Decimal(0)), 2),
        "settlement_currency": settlement_match.group(3).upper(),
        "settlement_amount": format_number(german_number(settlement_match.group(4)), 2),
        "account": settlement_match.group(1),
        "depot_number": first_group(r"Depot-Nr\.:\s*(\d+)", text),
        "transaction_number": first_group(r"Vorgangs-Nr\.:\s*(\d+)", text),
        "reference_number": first_group(r"Referenz-Nr\.:\s*(\d+)", text),
        "source_file": str(path.relative_to(source_root)),
    }


def candidate_paths(source_root: Path) -> list[Path]:
    return sorted(path for path in source_root.rglob("*.pdf") if path.parent.name.lower().endswith("abrechnungen"))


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
    parser = argparse.ArgumentParser(description="Extrahiert steuerliche Verkaufsgewinne aus Smartbroker-Abrechnungen.")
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
            row = parse_sale(path, args.source_root)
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
    required = ("tax_year", "execution_date", "isin", "quantity", "taxable_gain_gross", "settlement_amount")
    missing = [row for row in rows if any(not row[field] for field in required)]
    if missing:
        raise SystemExit(f"Pflichtfelder fehlen in {len(missing)} Verkaufsgewinnen.")
    if errors:
        raise SystemExit(f"{len(errors)} Verkaufsabrechnungen konnten nicht verarbeitet werden:\n" + "\n".join(errors))
    rows.sort(key=lambda row: (row["execution_date"], row["source_file"]))
    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))
    action = "geprüft" if args.dry_run else f"geschrieben nach {args.output}"
    print(f"{action}: {len(rows)} Verkaufsgewinne, {skipped} übersprungene Nicht-Verkäufe; PDFs: {sum(change_counts.values())}")


if __name__ == "__main__":
    main()
