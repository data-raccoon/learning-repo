from __future__ import annotations

import argparse
import csv
import os
import re
import tempfile
from pathlib import Path

from .state import change_kind, file_metadata, load_state, state_row, utc_now, write_state

try:
    import pdfplumber
except ModuleNotFoundError as exc:
    raise SystemExit("pdfplumber fehlt. Installiere requirements.txt, bevor du den Skill ausführst.") from exc


DEFAULT_SOURCE_ROOT = Path(r"C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-steuerbescheinigung.csv"
DEFAULT_STATE_CSV = PROJECT_ROOT / "data" / "state" / "smartbroker-steuerbescheinigung.processed.csv"
NUMBER = r"[\d.]+(?:,[\d]+)?"

FIELDS = [
    "document_type",
    "document_date",
    "tax_year",
    "capital_income_total",
    "stock_sale_gain",
    "sparer_pauschbetrag_used",
    "capital_gains_tax",
    "solidarity_surcharge",
    "church_tax",
    "foreign_tax_credited",
    "foreign_tax_not_credited",
    "source_file",
]


def german_number(value: str) -> str:
    return format(float(value.strip().replace(".", "").replace(",", ".")), ".2f")


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)


def first_group(pattern: str, text: str) -> str:
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def amount_after_label(label: str, text: str) -> str:
    value = first_group(rf"{label}\s+EUR\s+({NUMBER})", text)
    return german_number(value) if value else ""


def parse_certificate(path: Path, source_root: Path, text: str | None = None) -> dict[str, str] | None:
    text = pdf_text(path) if text is None else text
    if not re.search(r"Steuerbescheinigung", text, re.IGNORECASE):
        return None
    year = first_group(r"für\s+das\s+Kalenderjahr\s+(\d{4})", text)
    if not year:
        raise ValueError(f"Steuerjahr nicht gefunden: {path}")
    dates = re.findall(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
    return {
        "document_type": "Steuerbescheinigung",
        "document_date": (
            f"{dates[0][6:]}-{dates[0][3:5]}-{dates[0][:2]}" if dates else ""
        ),
        "tax_year": year,
        "capital_income_total": amount_after_label(r"Höhe\s+der\s+Kapitalerträge", text),
        "stock_sale_gain": amount_after_label(r"davon:\s*Gewinn\s+aus\s+Aktienveräußerungen", text),
        "sparer_pauschbetrag_used": amount_after_label(r"Höhe\s+des\s+in\s+Anspruch\s+genommenen\s+Sparer-Pauschbetrages", text),
        "capital_gains_tax": amount_after_label(r"Kapitalertragsteuer", text),
        "solidarity_surcharge": amount_after_label(r"Solidarit(?:ä|a)tszuschlag", text),
        "church_tax": amount_after_label(r"Kirchensteuer\s+zur\s+Kapitalertragsteuer", text),
        "foreign_tax_credited": amount_after_label(r"Summe\s+der\s+angerechneten\s+ausländischen\s+Steuer", text),
        "foreign_tax_not_credited": amount_after_label(r"Summe\s+der\s+anrechenbaren\s+noch\s+nicht\s+angerechneten\s+ausländischen\s+Steuer", text),
        "source_file": str(path.relative_to(source_root)),
    }


def candidate_paths(source_root: Path) -> list[Path]:
    tax_dir = source_root / "Steuer"
    return sorted(tax_dir.glob("*.pdf")) if tax_dir.is_dir() else []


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
    parser = argparse.ArgumentParser(description="Extrahiert Smartbroker-Jahressteuerbescheinigungen aus PDFs.")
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
            row = parse_certificate(path, args.source_root)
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
    required = ("tax_year", "capital_income_total", "sparer_pauschbetrag_used", "capital_gains_tax", "solidarity_surcharge")
    missing = [row for row in rows if any(not row[field] for field in required)]
    if missing:
        raise SystemExit(f"Pflichtfelder fehlen in {len(missing)} Steuerbescheinigungen.")
    if errors:
        raise SystemExit(f"{len(errors)} Steuerbescheinigungen konnten nicht verarbeitet werden:\n" + "\n".join(errors))
    rows.sort(key=lambda row: row["tax_year"])
    if not args.dry_run:
        write_csv(args.output, rows)
        write_state(args.state, list(state_rows.values()))
    action = "geprüft" if args.dry_run else f"geschrieben nach {args.output}"
    print(f"{action}: {len(rows)} Steuerbescheinigungen, {skipped} übersprungene Steuerdokumente")


if __name__ == "__main__":
    main()
