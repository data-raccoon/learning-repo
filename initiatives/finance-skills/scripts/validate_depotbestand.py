from __future__ import annotations

import argparse
import csv
import os
import re
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATEMENTS_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-depotaufstellung.csv"
DEFAULT_PORTFOLIO_XML = Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml")
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "reports" / "smartbroker-depotaufstellung.validation.csv"
SHARES_SCALE = Decimal(100_000_000)

FIELDS = [
    "statement_type",
    "period",
    "as_of_date",
    "source_file",
    "pdf_isin",
    "xml_isin",
    "security_name",
    "quantity_pdf",
    "quantity_xml",
    "quantity_delta_pdf_minus_xml",
    "pdf_market_value",
    "depot_value",
    "match_method",
    "status",
]


def german_number(value: str) -> Decimal:
    return Decimal(value.strip().replace(" ", "").replace(".", "").replace(",", "."))


def format_number(value: Decimal, places: int | None = None) -> str:
    if places is not None:
        value = value.quantize(Decimal(1).scaleb(-places))
    return format(value, "f")


def normalized_name(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]+", "", value)


def security_index(reference: str) -> int:
    match = re.search(r"security(?:\[(\d+)\])?$", reference)
    return int(match.group(1) or 1) if match else 0


def security_data(root: ET.Element) -> tuple[dict[str, str], dict[int, str], dict[str, list[tuple[str, Decimal, Decimal]]]]:
    securities_node = root.find("securities")
    names_by_isin: dict[str, str] = {}
    isin_by_index: dict[int, str] = {}
    split_events: dict[str, list[tuple[str, Decimal, Decimal]]] = defaultdict(list)
    for index, security in enumerate(list(securities_node) if securities_node is not None else [], start=1):
        isin = security.findtext("isin", "")
        if not isin:
            continue
        names_by_isin[isin] = security.findtext("name", "")
        isin_by_index[index] = isin
        for event in security.findall("./events/event"):
            if event.findtext("type", "") != "STOCK_SPLIT":
                continue
            date = event.findtext("date", "")[:10]
            ratio_match = re.fullmatch(r"\s*([\d.,]+)\s*:\s*([\d.,]+)\s*", event.findtext("details", ""))
            if not date or not ratio_match:
                continue
            ratio = (german_number(ratio_match.group(1)), german_number(ratio_match.group(2)))
            if ratio not in {(from_ratio, to_ratio) for _, from_ratio, to_ratio in split_events[isin]}:
                split_events[isin].append((date, *ratio))
    return names_by_isin, isin_by_index, split_events


def xml_transactions(
    root: ET.Element, isin_by_index: dict[int, str]
) -> tuple[dict[str, list[tuple[str, Decimal, str]]], list[str]]:
    transactions: dict[str, list[tuple[str, Decimal, str]]] = defaultdict(list)
    unsupported: list[str] = []
    positive = {"BUY", "DELIVERY_INBOUND"}
    negative = {"SELL", "DELIVERY_OUTBOUND"}
    for transaction in root.iter("portfolio-transaction"):
        transaction_type = transaction.findtext("type", "")
        if transaction_type not in positive | negative:
            if transaction_type:
                unsupported.append(transaction_type)
            continue
        security = transaction.find("security")
        date = transaction.findtext("date", "")[:10]
        shares_text = transaction.findtext("shares", "")
        if security is None or not date or not shares_text:
            continue
        isin = isin_by_index.get(security_index(security.attrib.get("reference", "")), "")
        if not isin:
            continue
        shares = Decimal(shares_text) / SHARES_SCALE
        transactions[isin].append((date, shares if transaction_type in positive else -shares, transaction_type))
    return transactions, sorted(set(unsupported))


def xml_holdings_at(
    as_of_date: str,
    transactions: dict[str, list[tuple[str, Decimal, str]]],
    applied_splits: dict[str, list[tuple[str, Decimal, str]]],
) -> dict[str, Decimal]:
    holdings: dict[str, Decimal] = {}
    for isin, entries in transactions.items():
        quantity = sum((shares for date, shares, _ in entries if date <= as_of_date), Decimal(0))
        for date, factor, direction in sorted(applied_splits.get(isin, [])):
            if direction == "forward" and date <= as_of_date:
                quantity *= factor
            elif direction == "backward" and as_of_date < date:
                quantity *= factor
        if quantity:
            holdings[isin] = quantity
    return holdings


def read_pdf_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def calibrate_split_events(
    pdf_rows: list[dict[str, str]],
    transactions: dict[str, list[tuple[str, Decimal, str]]],
    split_events: dict[str, list[tuple[str, Decimal, Decimal]]],
    tolerance: Decimal,
 ) -> dict[str, list[tuple[str, Decimal, str]]]:
    """Select XML split events that are not already reflected in transactions.

    The XML contains both pre-normalized historical events and newly added
    events. A split is applied only when the latest PDF snapshot before the
    event matches the raw transaction quantity and the first snapshot after
    the event matches the split-adjusted quantity. It also recognizes XMLs
    whose historical transaction quantities were updated to post-split units;
    in that case the inverse factor is applied only before the event date.
    """
    observations: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal(0))
    for row in pdf_rows:
        observations[(row["as_of_date"], row["isin"])] += Decimal(row["quantity"])
    dates = sorted({date for date, _ in observations})
    applied: dict[str, list[tuple[str, Decimal, str]]] = defaultdict(list)
    for isin, events in split_events.items():
        seen_ratios: set[tuple[Decimal, Decimal]] = set()
        for event_date, ratio_from, ratio_to in sorted(events):
            ratio = (ratio_from, ratio_to)
            if ratio in seen_ratios:
                continue
            seen_ratios.add(ratio)
            before_dates = [date for date in dates if date < event_date and (date, isin) in observations]
            after_dates = [date for date in dates if date >= event_date and (date, isin) in observations]
            if not before_dates or not after_dates:
                continue
            before_date = before_dates[-1]
            after_date = after_dates[0]
            raw_before = xml_holdings_at(before_date, transactions, {}).get(isin, Decimal(0))
            raw_after = xml_holdings_at(after_date, transactions, {}).get(isin, Decimal(0))
            pdf_before = observations[(before_date, isin)]
            pdf_after = observations[(after_date, isin)]
            # Portfolio Performance stores split ratios multiplier-first
            # (for example 5:1 means five post-split shares for one old
            # share). The multiplier is therefore the first XML component
            # divided by the second one.
            factor = ratio_from / ratio_to
            if (
                abs(raw_before - pdf_before) <= tolerance
                and abs(raw_after * factor - pdf_after) <= tolerance
                and abs(pdf_after - pdf_before) > tolerance
            ):
                applied[isin].append((event_date, factor, "forward"))
            elif (
                abs(raw_before * (Decimal(1) / factor) - pdf_before) <= tolerance
                and abs(raw_after - pdf_after) <= tolerance
                and abs(pdf_after - pdf_before) > tolerance
            ):
                applied[isin].append((event_date, Decimal(1) / factor, "backward"))
    return applied


def name_match(pdf_name: str, candidates: dict[str, str]) -> str | None:
    pdf_key = normalized_name(pdf_name)
    matches = [isin for isin, name in candidates.items() if normalized_name(name) in pdf_key or pdf_key in normalized_name(name)]
    return matches[0] if len(matches) == 1 else None


def resolve_pdf_security(
    row: dict[str, str], names_by_isin: dict[str, str], xml_holdings: dict[str, Decimal]
) -> tuple[str | None, str]:
    pdf_isin = row["isin"]
    if pdf_isin in xml_holdings:
        return pdf_isin, "ISIN"

    active_name_candidates = {
        isin: name for isin, name in names_by_isin.items() if xml_holdings.get(isin, Decimal(0))
    }
    historical_isin = name_match(row["security_name"], active_name_candidates)
    if historical_isin:
        return historical_isin, "security_name"
    if pdf_isin in names_by_isin:
        return pdf_isin, "ISIN"
    return None, "unmatched"


def comparison_rows(
    pdf_rows: list[dict[str, str]],
    names_by_isin: dict[str, str],
    transactions: dict[str, list[tuple[str, Decimal, str]]],
    applied_splits: dict[str, list[tuple[str, Decimal]]],
    tolerance: Decimal,
) -> list[dict[str, str]]:
    by_statement: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in pdf_rows:
        by_statement[(row["as_of_date"], row["source_file"])].append(row)

    rows: list[dict[str, str]] = []
    for (as_of_date, source_file), statement_rows in sorted(by_statement.items()):
        xml_holdings = xml_holdings_at(as_of_date, transactions, applied_splits)
        pdf_by_xml_isin: dict[str, dict[str, object]] = {}
        for row in statement_rows:
            pdf_isin = row["isin"]
            xml_isin, match_method = resolve_pdf_security(row, names_by_isin, xml_holdings)
            canonical_isin = xml_isin or pdf_isin
            entry = pdf_by_xml_isin.setdefault(
                canonical_isin,
                {"pdf_isins": [], "quantity": Decimal(0), "market_value": Decimal(0), "name": row["security_name"], "method": match_method},
            )
            if pdf_isin not in entry["pdf_isins"]:
                entry["pdf_isins"].append(pdf_isin)
            entry["quantity"] += Decimal(row["quantity"])
            entry["market_value"] += Decimal(row["market_value"])

        canonical_keys = set(pdf_by_xml_isin) | set(xml_holdings)
        for canonical_isin in sorted(canonical_keys):
            pdf_entry = pdf_by_xml_isin.get(canonical_isin)
            quantity_pdf = pdf_entry["quantity"] if pdf_entry else Decimal(0)
            quantity_xml = xml_holdings.get(canonical_isin, Decimal(0))
            delta = quantity_pdf - quantity_xml
            if abs(delta) <= tolerance:
                status = "OK"
            elif quantity_pdf and not quantity_xml:
                status = "NUR_IN_PDF"
            elif quantity_xml and not quantity_pdf:
                status = "NUR_IN_XML"
            else:
                status = "ABWEICHUNG"
            rows.append(
                {
                    "statement_type": statement_rows[0]["statement_type"],
                    "period": statement_rows[0]["period"],
                    "as_of_date": as_of_date,
                    "source_file": source_file,
                    "pdf_isin": ",".join(pdf_entry["pdf_isins"]) if pdf_entry else "",
                    "xml_isin": canonical_isin if canonical_isin in names_by_isin else "",
                    "security_name": (pdf_entry["name"] if pdf_entry else names_by_isin.get(canonical_isin, "")),
                    "quantity_pdf": format_number(quantity_pdf),
                    "quantity_xml": format_number(quantity_xml),
                    "quantity_delta_pdf_minus_xml": format_number(delta),
                    "pdf_market_value": format_number(pdf_entry["market_value"], 2) if pdf_entry else "",
                    "depot_value": statement_rows[0]["depot_value"],
                    "match_method": pdf_entry["method"] if pdf_entry else "nur_XML",
                    "status": status,
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8-sig", newline="", prefix=path.name + ".", suffix=".tmp", dir=path.parent, delete=False
        ) as stream:
            temporary_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_path, path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description="Vergleicht PDF-Depotaufstellungen mit dem XML-Bestand zum jeweiligen Stichtag.")
    parser.add_argument("--statements-csv", type=Path, default=DEFAULT_STATEMENTS_CSV)
    parser.add_argument("--portfolio-xml", type=Path, default=DEFAULT_PORTFOLIO_XML)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_CSV)
    parser.add_argument("--tolerance", type=Decimal, default=Decimal("0.00000001"))
    parser.add_argument("--dry-run", action="store_true", help="Nur pruefen und berichten, keine CSV schreiben.")
    args = parser.parse_args()

    if not args.statements_csv.is_file():
        raise SystemExit(f"Depotaufstellungs-CSV nicht gefunden: {args.statements_csv}")
    if not args.portfolio_xml.is_file():
        raise SystemExit(f"Portfolio-XML nicht gefunden: {args.portfolio_xml}")

    root = ET.parse(args.portfolio_xml).getroot()
    names_by_isin, isin_by_index, split_events = security_data(root)
    transactions, unsupported = xml_transactions(root, isin_by_index)
    pdf_rows = read_pdf_rows(args.statements_csv)
    applied_splits = calibrate_split_events(pdf_rows, transactions, split_events, args.tolerance)
    rows = comparison_rows(pdf_rows, names_by_isin, transactions, applied_splits, args.tolerance)
    if not rows:
        raise SystemExit("Keine Vergleichszeilen gefunden.")
    if not args.dry_run:
        write_csv(args.output, rows)

    ok = sum(row["status"] == "OK" for row in rows)
    mismatches = [row for row in rows if row["status"] != "OK"]
    action = "geprueft" if args.dry_run else f"geschrieben nach {args.output}"
    print(f"{action}: {len(rows)} Vergleichspositionen, {ok} OK, {len(mismatches)} Abweichungen")
    applied_summary = [
        f"{isin} x{format_number(factor)} ({direction})"
        for isin, events in sorted(applied_splits.items())
        for _, factor, direction in events
    ]
    if applied_summary:
        print(f"Angewendete XML-Splits: {', '.join(applied_summary)}")
    if unsupported:
        print(f"Nicht ausgewertete XML-Transaktionstypen: {', '.join(unsupported)}")
    for row in mismatches:
        print(
            f"{row['period']} {row['security_name']}: {row['status']} "
            f"PDF={row['quantity_pdf']} XML={row['quantity_xml']} "
            f"Delta={row['quantity_delta_pdf_minus_xml']} ({row['match_method']})"
        )


if __name__ == "__main__":
    main()
