"""Create an annual, assumption-based tax analysis from a Portfolio Performance XML.

The XML is read only. Interior years are complete; both boundary years are included
as explicitly labelled proxies using the adjacent complete year. PDF dividend events
are merged and deduplicated, while sale proceeds without a reliable taxable gain are
reported as review items and are not included in the tax base.
"""

from __future__ import annotations

import argparse
import csv
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


DEFAULT_XML = Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "reports"
REFERENCE_ACCOUNT_UUID = "e6e78370-2e56-434b-8e42-a124027c16bd"
PORTFOLIO_UUID = "ee75e63f-eaaf-4e55-aa5d-cc1809482e7b"
EURO = Decimal("0.01")


@dataclass
class DividendEvent:
    year: int
    date: str
    event_uuid: str
    isin: str
    wkn: str
    security_name: str
    quantity: str
    gross_cents: int
    settlement_cents: int
    german_tax_cents: int
    foreign_tax_cents: int
    fee_cents: int
    gross_source: str
    arithmetic_delta_cents: int
    source_file: str
    reference_number: str
    source_kind: str
    document_date: str = ""
    correction_rank: int = 0


def parse_date(value: str) -> datetime:
    return datetime.fromisoformat(value)


def cents_text(value: int) -> str:
    return f"{Decimal(value) / Decimal(100):.2f}"


def shares_text(value: str) -> str:
    return f"{Decimal(value) / Decimal(100_000_000):.8f}".rstrip("0").rstrip(".")


def sum_units(transaction: ET.Element, unit_type: str, foreign: bool | None = None) -> int:
    total = 0
    for unit in transaction.findall("./units/unit"):
        if unit.get("type") != unit_type:
            continue
        has_forex = unit.find("./forex") is not None or unit.find("./exchangeRate") is not None
        if foreign is not None and has_forex != foreign:
            continue
        amount = unit.find("./amount")
        total += int(amount.get("amount", "0")) if amount is not None else 0
    return total


def security_from_reference(reference: str, securities: list[ET.Element]) -> ET.Element | None:
    match = re.search(r"security(?:\[(\d+)\])?$", reference or "")
    if not match:
        return None
    index = int(match.group(1) or "1") - 1
    return securities[index] if 0 <= index < len(securities) else None


def transaction_security(transaction: ET.Element, securities: list[ET.Element]) -> tuple[str, str, str]:
    security = transaction.find("./security")
    reference = security.get("reference", "") if security is not None else ""
    resolved = security_from_reference(reference, securities)
    if resolved is None:
        return "", "", ""
    return (
        resolved.findtext("./isin", default=""),
        resolved.findtext("./wkn", default=""),
        resolved.findtext("./name", default=""),
    )


def find_by_uuid(root: ET.Element, tag: str, uuid: str) -> ET.Element:
    for node in root.iter(tag):
        if node.findtext("./uuid", default="") == uuid:
            return node
    raise ValueError(f"{tag} mit UUID nicht gefunden: {uuid}")


def dividend_event(transaction: ET.Element, securities: list[ET.Element], source_file: str) -> DividendEvent:
    date = transaction.findtext("./date", default="")
    year = parse_date(date).year
    isin, wkn, security_name = transaction_security(transaction, securities)
    settlement_cents = int(transaction.findtext("./amount", default="0"))
    tax_cents = sum_units(transaction, "TAX")
    foreign_tax_cents = sum_units(transaction, "TAX", foreign=True)
    german_tax_cents = tax_cents - foreign_tax_cents
    fee_cents = sum_units(transaction, "FEE")
    gross_value_cents = sum_units(transaction, "GROSS_VALUE")
    if gross_value_cents:
        gross_cents = gross_value_cents
        gross_source = "GROSS_VALUE"
    else:
        gross_cents = settlement_cents + tax_cents + fee_cents
        gross_source = "settlement_plus_tax_plus_fee"
    return DividendEvent(
        year=year,
        date=date[:10],
        event_uuid=transaction.findtext("./uuid", default=""),
        isin=isin,
        wkn=wkn,
        security_name=security_name,
        quantity=shares_text(transaction.findtext("./shares", default="0"))
        if transaction.findtext("./shares")
        else "",
        gross_cents=gross_cents,
        settlement_cents=settlement_cents,
        german_tax_cents=german_tax_cents,
        foreign_tax_cents=foreign_tax_cents,
        fee_cents=fee_cents,
        gross_source=gross_source,
        arithmetic_delta_cents=gross_cents - settlement_cents - tax_cents - fee_cents,
        source_file=source_file,
        reference_number=transaction.findtext("./uuid", default=""),
        source_kind="XML",
    )


def money_to_cents(value: str) -> int:
    if not value:
        return 0
    return int((Decimal(value.replace(",", ".")) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def pdf_dividend_events(path: Path, year: int | None = None) -> list[DividendEvent]:
    if not path.is_file():
        return []
    events: list[DividendEvent] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            payment_date = row.get("payment_date", "")
            if not payment_date or (year is not None and parse_date(payment_date).year != year):
                continue
            gross_cents = money_to_cents(row.get("gross_amount_eur", ""))
            settlement_cents = money_to_cents(row.get("settlement_amount", ""))
            german_tax_cents = (
                money_to_cents(row.get("capital_gains_tax", ""))
                + money_to_cents(row.get("solidarity_surcharge", ""))
                + money_to_cents(row.get("church_tax", ""))
            )
            foreign_tax_cents = money_to_cents(row.get("foreign_withholding_tax", ""))
            reference = row.get("reference_number", "") or row.get("transaction_number", "")
            events.append(
                DividendEvent(
                    year=parse_date(payment_date).year,
                    date=payment_date,
                    event_uuid=f"pdf-{reference}",
                    isin=row.get("isin", ""),
                    wkn=row.get("wkn", ""),
                    security_name=row.get("security_name", ""),
                    quantity=row.get("quantity", ""),
                    gross_cents=gross_cents,
                    settlement_cents=settlement_cents,
                    german_tax_cents=german_tax_cents,
                    foreign_tax_cents=foreign_tax_cents,
                    fee_cents=0,
                    gross_source="PDF_gross_amount_eur",
                    arithmetic_delta_cents=gross_cents
                    - settlement_cents
                    - german_tax_cents
                    - foreign_tax_cents,
                    source_file=row.get("source_file", path.name),
                    reference_number=reference,
                    source_kind="PDF",
                    document_date=row.get("document_date", ""),
                    correction_rank=1 if money_to_cents(row.get("foreign_tax_credit_change", "")) else 0,
                )
            )
    deduplicated: dict[tuple[str, str, str, int], DividendEvent] = {}
    for event in events:
        key = (event.date, event.isin, event.quantity, event.gross_cents)
        current = deduplicated.get(key)
        if current is None or (event.correction_rank, event.document_date, event.reference_number) > (
            current.correction_rank,
            current.document_date,
            current.reference_number,
        ):
            deduplicated[key] = event
    return list(deduplicated.values())


def allocate_largest_remainder(events: list[DividendEvent], total_cents: int) -> dict[str, int]:
    positive_base = sum(event.gross_cents for event in events if event.gross_cents > 0)
    if positive_base <= 0 or total_cents <= 0:
        return {event.event_uuid: 0 for event in events}
    total_cents = min(total_cents, positive_base)
    floors: dict[str, int] = {}
    remainders: list[tuple[int, str]] = []
    for event in events:
        numerator = total_cents * max(event.gross_cents, 0)
        floor_value, remainder = divmod(numerator, positive_base)
        floors[event.event_uuid] = floor_value
        remainders.append((remainder, event.event_uuid))
    missing = total_cents - sum(floors.values())
    for _, event_uuid in sorted(remainders, key=lambda item: (-item[0], item[1]))[:missing]:
        floors[event_uuid] += 1
    return floors


def merge_dividend_events(xml_events: list[DividendEvent], pdf_events: list[DividendEvent]) -> list[DividendEvent]:
    """Prefer a PDF event when it represents the same settlement, including value-date shifts."""
    merged = list(xml_events)
    for pdf_event in pdf_events:
        match_indices = [
            index
            for index, xml_event in enumerate(merged)
            if abs((parse_date(xml_event.date) - parse_date(pdf_event.date)).days) <= 7
            and xml_event.isin == pdf_event.isin
            and xml_event.quantity == pdf_event.quantity
        ]
        if not match_indices:
            merged.append(pdf_event)
        else:
            for index in reversed(match_indices):
                merged.pop(index)
            merged.append(pdf_event)
    return merged


def proxy_dividend_event(target_year: int, proxy_year: int, proxy_events: list[DividendEvent]) -> DividendEvent:
    gross_cents = sum(event.gross_cents for event in proxy_events)
    foreign_tax_cents = sum(event.foreign_tax_cents for event in proxy_events)
    fee_cents = sum(event.fee_cents for event in proxy_events)
    return DividendEvent(
        year=target_year,
        date=f"{target_year}-12-31",
        event_uuid=f"estimate-{target_year}-from-{proxy_year}",
        isin="",
        wkn="",
        security_name=f"GeschÃ¤tzte Dividende aus {proxy_year}",
        quantity="",
        gross_cents=gross_cents,
        settlement_cents=gross_cents - foreign_tax_cents - fee_cents,
        german_tax_cents=0,
        foreign_tax_cents=foreign_tax_cents,
        fee_cents=fee_cents,
        gross_source=f"proxy_from_{proxy_year}",
        arithmetic_delta_cents=0,
        source_file=f"derived:{proxy_year}",
        reference_number=f"estimate-{target_year}-from-{proxy_year}",
        source_kind="ESTIMATE",
    )


def round_cents(value: Decimal) -> int:
    return int(value.quantize(EURO, rounding=ROUND_HALF_UP) * 100)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Erstellt eine Jahres-Steueranalyse aus Portfolio-AI.xml.")
    parser.add_argument("--xml", type=Path, default=DEFAULT_XML)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--dividend-csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "extracts" / "smartbroker-dividende.csv",
    )
    parser.add_argument(
        "--tax-certificate-csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "extracts" / "smartbroker-steuerbescheinigung.csv",
    )
    args = parser.parse_args()

    if not args.xml.is_file():
        raise SystemExit(f"XML nicht gefunden: {args.xml}")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    root = ET.parse(args.xml).getroot()
    account = find_by_uuid(root, "account", REFERENCE_ACCOUNT_UUID)
    portfolio = find_by_uuid(root, "portfolio", PORTFOLIO_UUID)
    securities = list(root.findall("./securities/security"))

    portfolio_transactions = [
        transaction
        for transaction in portfolio.findall("./transactions/portfolio-transaction")
        if transaction.findtext("./date")
    ]
    if not portfolio_transactions:
        raise SystemExit("Keine datierten Portfolio-Transaktionen gefunden.")

    portfolio_dates = [parse_date(transaction.findtext("./date", default="")) for transaction in portfolio_transactions]
    first_year = min(date.year for date in portfolio_dates)
    last_year = max(date.year for date in portfolio_dates)
    complete_years = list(range(first_year + 1, last_year))
    analysis_years = list(range(first_year, last_year + 1))
    if not analysis_years:
        raise SystemExit("Keine vollständigen Kalenderjahre zwischen dem XML-Anfang und XML-Ende gefunden.")

    account_transactions = [
        transaction
        for transaction in account.findall("./transactions/account-transaction")
        if transaction.findtext("./date")
    ]
    dividend_events = [
        dividend_event(transaction, securities, args.xml.name)
        for transaction in account_transactions
        if transaction.findtext("./type") == "DIVIDENDS"
    ]
    pdf_events_all = pdf_dividend_events(args.dividend_csv)
    merged_dividend_events = merge_dividend_events(dividend_events, pdf_events_all)
    dividends_by_year: dict[int, list[DividendEvent]] = defaultdict(list)
    for event in merged_dividend_events:
        if event.year in analysis_years:
            dividends_by_year[event.year].append(event)

    if first_year not in dividends_by_year and complete_years and dividends_by_year[complete_years[0]]:
        proxy_year = complete_years[0]
        proxy_events = dividends_by_year[proxy_year]
        proxy_gross_cents = sum(event.gross_cents for event in proxy_events)
        proxy_foreign_tax_cents = sum(event.foreign_tax_cents for event in proxy_events)
        proxy_fee_cents = sum(event.fee_cents for event in proxy_events)
        dividends_by_year[first_year] = [
            DividendEvent(
                year=first_year,
                date=f"{first_year}-12-31",
                event_uuid=f"estimate-{first_year}-from-{proxy_year}",
                isin="",
                wkn="",
                security_name="Geschätzte XML-Jahresdividende",
                quantity="",
                gross_cents=proxy_gross_cents,
                settlement_cents=proxy_gross_cents - proxy_foreign_tax_cents - proxy_fee_cents,
                german_tax_cents=0,
                foreign_tax_cents=proxy_foreign_tax_cents,
                fee_cents=proxy_fee_cents,
                gross_source=f"proxy_from_{proxy_year}_xml",
                arithmetic_delta_cents=0,
                source_file=f"derived:{proxy_year}",
                reference_number=f"estimate-{first_year}-from-{proxy_year}",
                source_kind="ESTIMATE",
            )
        ]

    if last_year not in complete_years and last_year > first_year and dividends_by_year[last_year - 1]:
        dividends_by_year[last_year] = [
            proxy_dividend_event(last_year, last_year - 1, dividends_by_year[last_year - 1])
        ]

    tax_certificates: dict[int, dict[str, str]] = {}
    if args.tax_certificate_csv.is_file():
        with args.tax_certificate_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                if row.get("tax_year", "").isdigit():
                    tax_certificates[int(row["tax_year"])] = row

    audit_rows: list[dict[str, object]] = []
    summary_rows: list[dict[str, object]] = []
    for year in analysis_years:
        events = sorted(dividends_by_year[year], key=lambda event: (event.date, event.event_uuid))
        positive_base_cents = sum(event.gross_cents for event in events if event.gross_cents > 0)
        spa_used_cents = min(100_000, positive_base_cents)
        spa_allocations = allocate_largest_remainder(events, spa_used_cents)
        normalized_taxable_cents = 0
        normalized_capital_tax_cents = 0
        normalized_soli_cents = 0
        foreign_tax_cents = 0
        actual_german_tax_cents = 0
        actual_settlement_cents = 0
        dividend_fee_cents = 0
        arithmetic_review_count = 0
        xml_dividend_gross_cents = sum(event.gross_cents for event in events if event.source_kind == "XML")
        pdf_dividend_gross_cents = sum(event.gross_cents for event in events if event.source_kind == "PDF")
        estimated_dividend_gross_cents = sum(event.gross_cents for event in events if event.source_kind == "ESTIMATE")

        for event in events:
            spa_event_cents = spa_allocations[event.event_uuid]
            taxable_cents = max(event.gross_cents - spa_event_cents, 0)
            capital_tax_cents = round_cents(Decimal(taxable_cents) / 100 * Decimal("0.25"))
            soli_cents = round_cents(Decimal(capital_tax_cents) / 100 * Decimal("0.055"))
            normalized_net_cents = (
                event.gross_cents
                - event.foreign_tax_cents
                - event.fee_cents
                - capital_tax_cents
                - soli_cents
            )
            normalized_taxable_cents += taxable_cents
            normalized_capital_tax_cents += capital_tax_cents
            normalized_soli_cents += soli_cents
            foreign_tax_cents += event.foreign_tax_cents
            actual_german_tax_cents += event.german_tax_cents
            actual_settlement_cents += event.settlement_cents
            dividend_fee_cents += event.fee_cents
            if event.source_kind == "ESTIMATE":
                arithmetic_status = "estimated"
            else:
                arithmetic_status = "ok" if event.arithmetic_delta_cents == 0 else "review_required"
            if arithmetic_status == "review_required":
                arithmetic_review_count += 1
            audit_rows.append(
                {
                    "event_type": "DIVIDENDS_ESTIMATE" if event.source_kind == "ESTIMATE" else "DIVIDENDS",
                    "tax_year": year,
                    "event_date": event.date,
                    "event_uuid": event.event_uuid,
                    "isin": event.isin,
                    "wkn": event.wkn,
                    "security_name": event.security_name,
                    "quantity": event.quantity,
                    "gross_amount_eur": cents_text(event.gross_cents),
                    "gross_source": event.gross_source,
                    "actual_settlement_eur": cents_text(event.settlement_cents),
                    "actual_german_tax_eur": cents_text(event.german_tax_cents),
                    "actual_foreign_withholding_eur": cents_text(event.foreign_tax_cents),
                    "fees_eur": cents_text(event.fee_cents),
                    "fair_sparer_pauschbetrag_eur": cents_text(spa_event_cents),
                    "normalized_taxable_base_eur": cents_text(taxable_cents),
                    "normalized_capital_gains_tax_eur": cents_text(capital_tax_cents),
                    "normalized_solidarity_surcharge_eur": cents_text(soli_cents),
                    "normalized_net_cash_eur": cents_text(normalized_net_cents),
                    "arithmetic_delta_eur": cents_text(event.arithmetic_delta_cents),
                    "status": arithmetic_status,
                    "source_file": event.source_file,
                    "reference_number": event.reference_number,
                    "source_kind": event.source_kind,
                    "assumptions": "XML/PDF-Dividendenbuchung; Quellensteuer über TAX-Unit bzw. PDF-Feld; Kirchensteuer 0",
                }
            )

        sales = [
            transaction
            for transaction in portfolio_transactions
            if transaction.findtext("./type") == "SELL" and parse_date(transaction.findtext("./date", default="")).year == year
        ]
        for sale in sales:
            isin, wkn, security_name = transaction_security(sale, securities)
            proceeds = int(sale.findtext("./amount", default="0"))
            audit_rows.append(
                {
                    "event_type": "SELL",
                    "tax_year": year,
                    "event_date": sale.findtext("./date", default="")[:10],
                    "event_uuid": sale.findtext("./uuid", default=""),
                    "isin": isin,
                    "wkn": wkn,
                    "security_name": security_name,
                    "quantity": sale.findtext("./shares", default=""),
                    "gross_amount_eur": "",
                    "gross_source": "",
                    "actual_settlement_eur": cents_text(proceeds),
                    "actual_german_tax_eur": "",
                    "actual_foreign_withholding_eur": "",
                    "fees_eur": "",
                    "fair_sparer_pauschbetrag_eur": "0.00",
                    "normalized_taxable_base_eur": "0.00",
                    "normalized_capital_gains_tax_eur": "0.00",
                    "normalized_solidarity_surcharge_eur": "0.00",
                    "normalized_net_cash_eur": "",
                    "arithmetic_delta_eur": "",
                    "status": "review_required",
                    "source_file": args.xml.name,
                    "reference_number": sale.findtext("./uuid", default=""),
                    "source_kind": "XML",
                    "assumptions": "Verkaufserlös vorhanden, steuerlicher Gewinn/Verlust und Verlusttopf in XML nicht belastbar belegt",
                }
            )

        status_parts: list[str] = []
        if sales:
            status_parts.append(f"{len(sales)} Verkauf(e) ohne belastbaren steuerlichen Gewinn")
        if arithmetic_review_count:
            status_parts.append(f"{arithmetic_review_count} Dividenden mit Rechenabweichung")
        certificate = tax_certificates.get(year)
        certificate_base_cents = money_to_cents(certificate.get("capital_income_total", "")) if certificate else 0
        certificate_delta_cents = positive_base_cents - certificate_base_cents if certificate else 0
        source_control_status = "not_available"
        if certificate:
            source_control_status = "matches" if abs(certificate_delta_cents) <= 1 else "review_required"
            if source_control_status == "review_required":
                status_parts.append(
                    f"XML/PDF-Basis weicht um {cents_text(certificate_delta_cents)} EUR von der Steuerbescheinigung ab"
                )
        if year in {first_year, last_year}:
            status = "estimated_review_required" if status_parts else "estimated"
        else:
            status = "review_required" if status_parts else "assumption_based"
        scope_status = "estimated_boundary" if year in {first_year, last_year} else "complete"
        source_basis = "XML"
        if year == first_year:
            source_basis = "estimate_from_next_full_xml_year"
        elif year == last_year:
            source_basis = "estimate_from_previous_full_xml_year"
        elif any(event.source_kind == "PDF" for event in events):
            source_basis = "XML_plus_PDF_dividend_extract"
        actual_account_taxes = sum(
            int(transaction.findtext("./amount", default="0"))
            for transaction in account_transactions
            if transaction.findtext("./type") == "TAXES" and parse_date(transaction.findtext("./date", default="")).year == year
        )
        actual_tax_refunds = sum(
            int(transaction.findtext("./amount", default="0"))
            for transaction in account_transactions
            if transaction.findtext("./type") == "TAX_REFUND" and parse_date(transaction.findtext("./date", default="")).year == year
        )
        summary_rows.append(
            {
                "tax_year": year,
                "scope_status": scope_status,
                "analysis_status": status,
                "source_basis": source_basis,
                "dividend_events": len(events),
                "xml_dividend_events": sum(event.source_kind == "XML" for event in events),
                "pdf_dividend_events": sum(event.source_kind == "PDF" for event in events),
                "estimated_dividend_events": sum(event.source_kind == "ESTIMATE" for event in events),
                "xml_dividend_gross_eur": cents_text(xml_dividend_gross_cents),
                "pdf_dividend_gross_eur": cents_text(pdf_dividend_gross_cents),
                "estimated_dividend_gross_eur": cents_text(estimated_dividend_gross_cents),
                "positive_base_gross_eur": cents_text(positive_base_cents),
                "known_sale_gain_eur": "0.00",
                "losses_used_eur": "0.00",
                "positive_base_after_losses_eur": cents_text(positive_base_cents),
                "sparer_pauschbetrag_assumption_eur": "1000.00",
                "sparer_pauschbetrag_used_eur": cents_text(spa_used_cents),
                "normalized_taxable_base_eur": cents_text(normalized_taxable_cents),
                "normalized_capital_gains_tax_eur": cents_text(normalized_capital_tax_cents),
                "normalized_solidarity_surcharge_eur": cents_text(normalized_soli_cents),
                "normalized_church_tax_eur": "0.00",
                "actual_foreign_withholding_eur": cents_text(foreign_tax_cents),
                "actual_german_tax_in_dividends_eur": cents_text(actual_german_tax_cents),
                "actual_dividend_settlement_eur": cents_text(actual_settlement_cents),
                "normalized_dividend_cash_accumulated_eur": cents_text(
                    positive_base_cents
                    - foreign_tax_cents
                    - dividend_fee_cents
                    - normalized_capital_tax_cents
                    - normalized_soli_cents
                ),
                "dividend_fees_eur": cents_text(dividend_fee_cents),
                "tax_certificate_capital_income_eur": cents_text(certificate_base_cents) if certificate else "",
                "tax_certificate_capital_gains_tax_eur": certificate.get("capital_gains_tax", "") if certificate else "",
                "tax_certificate_solidarity_surcharge_eur": certificate.get("solidarity_surcharge", "") if certificate else "",
                "tax_certificate_delta_eur": cents_text(certificate_delta_cents) if certificate else "",
                "tax_certificate_control_status": source_control_status,
                "actual_account_taxes_eur": cents_text(actual_account_taxes),
                "actual_tax_refunds_eur": cents_text(actual_tax_refunds),
                "sale_events_review_required": len(sales),
                "open_review_items": " | ".join(status_parts),
                "assumptions": "25% Kapitalertragsteuer; Soli 5,5% auf Kapitalertragsteuer; Kirchensteuer 0; SPA 1.000 EUR; Dividendengebühren als Cash-Abzug; 2019 Proxy aus 2020; 2026 Proxy aus 2025; PDF-Dividenden 2023-2025 dedupliziert; keine geschätzten Verkaufsgewinne",
            }
        )

    scope_rows = []
    for year in range(first_year, last_year + 1):
        scope_rows.append(
            {
                "tax_year": year,
                "scope_status": (
                    "estimated_boundary"
                    if year in {first_year, last_year}
                    else "complete"
                    if year in complete_years
                    else "excluded_incomplete"
                ),
                "first_portfolio_event": min(
                    transaction.findtext("./date", default="")[:10]
                    for transaction in portfolio_transactions
                    if parse_date(transaction.findtext("./date", default="")).year == year
                ),
                "last_portfolio_event": max(
                    transaction.findtext("./date", default="")[:10]
                    for transaction in portfolio_transactions
                    if parse_date(transaction.findtext("./date", default="")).year == year
                ),
                "portfolio_event_count": sum(
                    parse_date(transaction.findtext("./date", default="")).year == year
                    for transaction in portfolio_transactions
                ),
                "reason": "geschätzt aus dem ersten vollständigen Folgejahr"
                if year == first_year
                else "vollständiges Kalenderjahr zwischen XML-Anfang und XML-Ende"
                if year in complete_years
                else "XML beginnt oder endet innerhalb dieses Kalenderjahres",
            }
        )

    summary_fields = list(summary_rows[0].keys())
    audit_fields = list(audit_rows[0].keys()) if audit_rows else []
    scope_fields = list(scope_rows[0].keys())
    write_csv(args.output_dir / "smartbroker-portfolio-xml-steueranalyse.csv", summary_fields, summary_rows)
    write_csv(args.output_dir / "smartbroker-portfolio-xml-steueranalyse.audit.csv", audit_fields, audit_rows)
    write_csv(args.output_dir / "smartbroker-portfolio-xml-steueranalyse.scope.csv", scope_fields, scope_rows)

    print(f"Vollständige Jahre: {', '.join(map(str, complete_years))}")
    print(f"Jahreszeilen: {len(summary_rows)}")
    print(f"Auditzeilen: {len(audit_rows)}")
    print(f"Ausgabe: {args.output_dir / 'smartbroker-portfolio-xml-steueranalyse.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
