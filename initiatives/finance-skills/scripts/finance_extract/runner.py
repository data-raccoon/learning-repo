from __future__ import annotations

import argparse
import csv
import os
import tempfile
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from .classifier import Classification, classify
from . import (
    parser_depotaufstellung,
    parser_dividende,
    parser_steuerbescheinigung,
    parser_verkaufsgewinn,
    parser_vorabpauschale,
    parser_wertpapierabrechnung,
    parser_wertpapiersplit,
)

from .state import STATE_FIELDS, file_metadata, load_state, state_row, utc_now

try:
    import pdfplumber
except ModuleNotFoundError as exc:
    raise SystemExit("pdfplumber fehlt. Installiere requirements.txt, bevor der Batch-Extraktor ausgeführt wird.") from exc


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE_ROOT = Path(r"C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot")
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "extracts"
DEFAULT_STATE = PROJECT_ROOT / "data" / "state" / "smartbroker-extract-batch.processed.csv"
DEFAULT_PORTFOLIO_XML = Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml")


@dataclass(frozen=True)
class ParserSpec:
    name: str
    module: Any
    output_name: str
    required: tuple[str, ...]
    parse: Callable[..., Any]


PARSERS: dict[str, ParserSpec] = {
    "wertpapierabrechnung": ParserSpec(
        "wertpapierabrechnung",
        parser_wertpapierabrechnung,
        "smartbroker-wertpapierkauf.csv",
        ("isin", "quantity", "execution_date", "settlement_amount"),
        parser_wertpapierabrechnung.parse_settlement,
    ),
    "verkaufsgewinn": ParserSpec(
        "verkaufsgewinn",
        parser_verkaufsgewinn,
        "smartbroker-verkaufsgewinn.csv",
        ("tax_year", "isin", "quantity", "taxable_gain_gross", "settlement_amount"),
        parser_verkaufsgewinn.parse_sale,
    ),
    "dividende": ParserSpec(
        "dividende",
        parser_dividende,
        "smartbroker-dividende.csv",
        ("payment_date", "isin", "quantity", "gross_amount_eur", "settlement_amount"),
        parser_dividende.parse_dividend,
    ),
    "vorabpauschale": ParserSpec(
        "vorabpauschale",
        parser_vorabpauschale,
        "smartbroker-vorabpauschale.csv",
        ("payment_date", "isin", "quantity", "taxable_amount_gross", "settlement_amount"),
        parser_vorabpauschale.parse_vorabpauschale,
    ),
    "wertpapiersplit": ParserSpec(
        "wertpapiersplit",
        parser_wertpapiersplit,
        "smartbroker-wertpapiersplit.csv",
        ("event_date", "isin", "old_quantity", "new_quantity"),
        parser_wertpapiersplit.parse_split,
    ),
    "steuerbescheinigung": ParserSpec(
        "steuerbescheinigung",
        parser_steuerbescheinigung,
        "smartbroker-steuerbescheinigung.csv",
        ("tax_year", "capital_income_total", "sparer_pauschbetrag_used", "capital_gains_tax"),
        parser_steuerbescheinigung.parse_certificate,
    ),
    "depotaufstellung": ParserSpec(
        "depotaufstellung",
        parser_depotaufstellung,
        "smartbroker-depotaufstellung.csv",
        ("statement_type", "as_of_date", "isin", "quantity", "market_value", "depot_value"),
        parser_depotaufstellung.parse_statement,
    ),
}

BATCH_STATE_FIELDS = [*STATE_FIELDS, "document_types", "classification_reason", "error"]


def extract_pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text(x_tolerance=2, y_tolerance=3) or "" for page in pdf.pages)
    return text.replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")


def write_batch_state(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            prefix=path.name + ".",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=BATCH_STATE_FIELDS, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda row: row["source_file"]))
        os.replace(temporary_path, path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def read_output(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def remove_source_rows(output_rows: list[dict[str, str]], source_file: str) -> None:
    output_rows[:] = [row for row in output_rows if row.get("source_file") != source_file]


def skipped_state_row(metadata: dict[str, str], previous: dict[str, str], seen_at: str) -> dict[str, str]:
    return {
        **previous,
        **metadata,
        "status": "skipped",
        "first_seen_utc": previous.get("first_seen_utc") or seen_at,
        "last_seen_utc": seen_at,
        "last_processed_utc": previous.get("last_processed_utc", ""),
    }


def _rows(value: dict[str, str] | list[dict[str, str]] | None) -> list[dict[str, str]]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _validate(rows: list[dict[str, str]], spec: ParserSpec, path: Path) -> None:
    missing = [row for row in rows if any(not row.get(field) for field in spec.required)]
    if missing:
        raise ValueError(f"{len(missing)} Zeilen von {path.name} fehlen Pflichtfelder für {spec.name}: {spec.required}")


def _enrich(rows: list[dict[str, str]], type_name: str, portfolio_xml: Path) -> None:
    if not rows or not portfolio_xml.is_file():
        return
    if type_name == "wertpapierabrechnung":
        existing, names = parser_wertpapierabrechnung.portfolio_data(portfolio_xml)
        for row in rows:
            row["security_name"] = names.get(row["isin"], "")
            key = (row["isin"], row["execution_date"], abs(Decimal(row["quantity"])))
            row["likely_existing_in_portfolio"] = "JA" if any(
                isin == key[0] and date == key[1] and quantity == key[2]
                for isin, date, quantity in existing
            ) else "NEIN"
    elif type_name == "wertpapiersplit":
        existing = parser_wertpapiersplit.portfolio_split_events(portfolio_xml)
        for row in rows:
            key = (row["isin"], row["event_date"], Decimal(row["ratio_to"]), Decimal(row["ratio_from"]))
            row["likely_existing_in_portfolio"] = "JA" if any(
                isin == key[0] and date == key[1] and to == key[2] and from_ == key[3]
                for isin, date, to, from_ in existing
            ) else "NEIN"


def run(
    source_root: Path,
    output_dir: Path,
    state_path: Path,
    portfolio_xml: Path,
    dry_run: bool,
    only: set[str] | None = None,
    mode: str = "skip",
) -> int:
    if not source_root.is_dir():
        raise SystemExit(f"Quellordner nicht gefunden: {source_root}")
    selected = set(PARSERS) if not only else only
    unknown: list[str] = []
    ambiguous: list[str] = []
    errors: list[str] = []
    skipped = 0
    processed = 0
    previous_state = {} if mode == "rebuild" else load_state(state_path)
    output_rows: dict[str, list[dict[str, str]]] = {
        name: []
        if mode == "rebuild"
        else read_output(output_dir / PARSERS[name].output_name)
        for name in selected
    }
    state_rows: list[dict[str, str]] = []
    scan_time = utc_now()
    pdf_paths = sorted(source_root.rglob("*.pdf"))

    for path in pdf_paths:
        metadata = file_metadata(path, source_root)
        previous = previous_state.get(metadata["source_file"])
        can_skip = (
            mode == "skip"
            and previous is not None
            and previous.get("sha256") == metadata["sha256"]
            and previous.get("status") in {"extracted", "unknown", "ambiguous", "filtered", "skipped"}
            and all((output_dir / PARSERS[type_name].output_name).is_file() for type_name in selected)
        )
        if can_skip:
            state_rows.append(skipped_state_row(metadata, previous, scan_time))
            skipped += 1
            continue

        processed += 1
        try:
            text = extract_pdf_text(path)
            classification: Classification = classify(path, text)
        except Exception as exc:
            message = f"{path}: PDF konnte nicht gelesen werden: {exc}"
            errors.append(message)
            state_rows.append({**state_row(metadata, previous, "error", scan_time), "document_types": "", "classification_reason": "", "error": str(exc)})
            continue

        document_types = tuple(name for name in classification.document_types if name in selected)
        document_errors: list[str] = []
        if classification.status == "ambiguous":
            ambiguous.append(str(path.relative_to(source_root)))
            status = "ambiguous"
            document_types = ()
        elif not document_types:
            if classification.status == "unknown":
                unknown.append(str(path.relative_to(source_root)))
            status = "unknown" if classification.status == "unknown" else "filtered"
        else:
            for type_name in document_types:
                spec = PARSERS[type_name]
                try:
                    rows = _rows(spec.parse(path, source_root, text))
                    _enrich(rows, type_name, portfolio_xml)
                    _validate(rows, spec, path)
                    remove_source_rows(output_rows[type_name], metadata["source_file"])
                    output_rows[type_name].extend(rows)
                except Exception as exc:
                    message = f"{path}: {type_name}: {exc}"
                    document_errors.append(message)
                    errors.append(message)
            status = "error" if document_errors else "extracted"

        state_rows.append(
            {
                **state_row(metadata, previous, status, scan_time),
                "document_types": ",".join(document_types),
                "classification_reason": classification.reason,
                "error": " | ".join(document_errors),
            }
        )

    for source_file, previous in previous_state.items():
        if not any(row["source_file"] == source_file for row in state_rows):
            state_rows.append({**previous, "status": "missing", "document_types": previous.get("document_types", ""), "classification_reason": previous.get("classification_reason", ""), "error": previous.get("error", "")})

    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
        for type_name, rows in output_rows.items():
            spec = PARSERS[type_name]
            output_path = output_dir / spec.output_name
            if not rows:
                if mode == "rebuild" and output_path.is_file():
                    output_path.unlink()
                continue
            spec.module.write_csv(output_path, sorted(rows, key=lambda row: row.get("source_file", "")))
        write_batch_state(state_path, state_rows)

    print(f"PDFs gefunden: {len(pdf_paths)} | verarbeitet: {processed} | übersprungen: {skipped}")
    for type_name in sorted(selected):
        print(f"{type_name}: {len(output_rows[type_name])} Zeilen")
    print(f"Unbekannt: {len(unknown)} | Mehrdeutig: {len(ambiguous)} | Fehler: {len(errors)} | Modus: {'dry-run' if dry_run else 'geschrieben'}")
    if unknown:
        print("Unbekannte PDFs:")
        for name in unknown:
            print(f"  - {name}")
    if ambiguous:
        print("Mehrdeutige PDFs:")
        for name in ambiguous:
            print(f"  - {name}")
    if errors:
        print("Fehler:")
        for message in errors:
            print(f"  - {message}")
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Kategorisiert und extrahiert alle Smartbroker-PDFs in einem Batchlauf.")
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--portfolio-xml", type=Path, default=DEFAULT_PORTFOLIO_XML)
    parser.add_argument("--only", nargs="+", choices=sorted(PARSERS), help="Nur bestimmte Dokumenttypen verarbeiten.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--skip", action="store_true", help="Unveränderte bereits erfolgreich geprüfte PDFs überspringen (Standard).")
    mode.add_argument("--force", action="store_true", help="Alle vorhandenen PDFs erneut klassifizieren und extrahieren.")
    mode.add_argument("--rebuild", action="store_true", help="Alle Ausgaben und den Batchstatus aus dem aktuellen PDF-Bestand neu erzeugen.")
    parser.add_argument("--dry-run", action="store_true", help="Nur prüfen und berichten, keine CSVs oder Statusdatei schreiben.")
    args = parser.parse_args()
    if args.rebuild and args.only:
        parser.error("--rebuild kann nicht mit --only kombiniert werden.")
    selected = set(args.only) if args.only else None
    selected_mode = "rebuild" if args.rebuild else "force" if args.force else "skip"
    return run(args.source_root, args.output_dir, args.state, args.portfolio_xml, args.dry_run, selected, selected_mode)


if __name__ == "__main__":
    raise SystemExit(main())
