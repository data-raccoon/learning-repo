"""Materialize normalized dividend events for 2024/2025 and a 2026 proxy.

The refreshed annual-analysis audit is authoritative. PDF events are matched
to older XML value-date bookings so a dividend is not counted twice when the
bank posted it on a different day or in the following calendar year.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import tempfile
import uuid
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from re import search, sub

from lxml import etree


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TARGET_YEARS = {2024, 2025, 2026}
PDF_MATCH_YEARS = {2023, 2024, 2025}
REFERENCE_ACCOUNT_UUID = "e6e78370-2e56-434b-8e42-a124027c16bd"
MARKER = "Normalisierte Dividende"
SHARES_SCALE = Decimal("100000000")


def cents(value: str | None) -> int:
    if not value:
        return 0
    return int((Decimal(value.replace(",", ".")) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def money_text(value: int) -> str:
    return f"{Decimal(value) / Decimal(100):.2f}"


def year_of(transaction: etree._Element) -> int:
    value = (transaction.findtext("date") or "")[:4]
    return int(value) if value.isdigit() else 0


def unit_amount(unit: etree._Element) -> int:
    amount = unit.find("amount")
    return int(amount.get("amount", "0")) if amount is not None else 0


def unit_total(transaction: etree._Element, unit_type: str, foreign: bool | None = None) -> int:
    total = 0
    for unit in transaction.findall("./units/unit"):
        if unit.get("type") != unit_type:
            continue
        has_forex = unit.find("forex") is not None or unit.find("exchangeRate") is not None
        if foreign is not None and has_forex != foreign:
            continue
        total += unit_amount(unit)
    return total


def parse_audit(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    return [
        row
        for row in rows
        if row.get("event_type", "").startswith("DIVIDENDS")
        and int(row.get("tax_year", "0")) in TARGET_YEARS | PDF_MATCH_YEARS
    ]


def parse_pdf_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    return {
        row.get("reference_number", "") or row.get("transaction_number", ""): row
        for row in rows
        if row.get("reference_number", "") or row.get("transaction_number", "")
    }


def resolve_isin(transaction: etree._Element, securities: list[etree._Element]) -> str:
    security = transaction.find("security")
    if security is None:
        return ""
    match = search(r"security(?:\[(\d+)\])?$", security.get("reference", ""))
    if not match:
        return ""
    index = int(match.group(1) or "1") - 1
    return securities[index].findtext("isin") if 0 <= index < len(securities) else ""


def security_references(securities: list[etree._Element]) -> dict[str, str]:
    return {
        security.findtext("isin"): f"../../../../../securities/security{'' if index == 1 else f'[{index}]'}"
        for index, security in enumerate(securities, start=1)
        if security.findtext("isin")
    }


def ensure_missing_securities(
    securities_node: etree._Element,
    securities: list[etree._Element],
    audit_rows: list[dict[str, str]],
    pdf_rows: dict[str, dict[str, str]],
) -> list[etree._Element]:
    existing = {security.findtext("isin") for security in securities}
    for row in audit_rows:
        isin = row.get("isin", "")
        if not isin or isin in existing or not row.get("security_name"):
            continue
        normalized_name = row["security_name"].rstrip(".").lower()
        base = next(
            (
                security
                for security in securities
                if (security.findtext("name") or "").rstrip(".").lower() == normalized_name
            ),
            None,
        )
        if base is None:
            raise ValueError(f"Keine XML-Sicherheitsvorlage für neue ISIN gefunden: {isin}")
        security = deepcopy(base)
        set_text(security, "uuid", str(uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-ai:security:{isin}")))
        set_text(security, "name", row["security_name"].rstrip("."))
        set_text(security, "isin", isin)
        if row.get("wkn"):
            set_text(security, "wkn", row["wkn"])
        prices = security.find("prices")
        if prices is not None:
            for child in list(prices):
                prices.remove(child)
        latest = security.find("latest")
        if latest is not None:
            security.remove(latest)
        events = security.find("events")
        if events is not None:
            for child in list(events):
                events.remove(child)
        securities_node.append(security)
        securities.append(security)
        existing.add(isin)
    return securities


def set_text(parent: etree._Element, tag: str, value: str) -> etree._Element:
    node = parent.find(tag)
    if node is None:
        node = etree.Element(tag)
        parent.append(node)
    node.text = value
    return node


def set_note(transaction: etree._Element, note: str) -> None:
    existing = transaction.find("note")
    if existing is not None:
        existing.text = note
        return
    note_node = etree.Element("note")
    note_node.text = note
    updated_at = transaction.find("updatedAt")
    if updated_at is None:
        transaction.append(note_node)
    else:
        transaction.insert(transaction.index(updated_at), note_node)


def clear_units(transaction: etree._Element) -> etree._Element:
    units = transaction.find("units")
    if units is None:
        units = etree.Element("units")
        updated_at = transaction.find("updatedAt")
        if updated_at is None:
            transaction.append(units)
        else:
            transaction.insert(transaction.index(updated_at), units)
    for child in list(units):
        units.remove(child)
    return units


def add_amount_unit(
    units: etree._Element,
    unit_type: str,
    amount_cents: int,
    *,
    foreign_currency: str | None = None,
    foreign_amount: int | None = None,
    exchange_rate: str | None = None,
) -> None:
    unit = etree.SubElement(units, "unit", type=unit_type)
    etree.SubElement(unit, "amount", currency="EUR", amount=str(amount_cents))
    if foreign_currency is not None:
        etree.SubElement(unit, "forex", currency=foreign_currency, amount=str(foreign_amount if foreign_amount is not None else amount_cents))
        etree.SubElement(unit, "exchangeRate").text = exchange_rate or "1.0000000000"


def add_pdf_units(units: etree._Element, audit: dict[str, str], pdf: dict[str, str] | None) -> None:
    gross_cents = cents(audit.get("gross_amount_eur"))
    foreign_cents = cents(audit.get("actual_foreign_withholding_eur"))
    local_tax_cents = cents(audit.get("normalized_capital_gains_tax_eur")) + cents(audit.get("normalized_solidarity_surcharge_eur"))
    conversion_rate = Decimal((pdf or {}).get("conversion_rate", "1") or "1")
    foreign_currency = (pdf or {}).get("conversion_to_currency") or "EUR"
    exchange_rate = (Decimal("1") / conversion_rate).quantize(Decimal("0.0000000001"), rounding=ROUND_HALF_UP)
    original_gross = cents((pdf or {}).get("gross_amount_original"))
    original_foreign = int((Decimal(foreign_cents) * conversion_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if original_gross and pdf and pdf.get("conversion_to_currency"):
        add_amount_unit(
            units,
            "GROSS_VALUE",
            gross_cents,
            foreign_currency=foreign_currency,
            foreign_amount=original_gross,
            exchange_rate=f"{exchange_rate:.10f}",
        )
    else:
        add_amount_unit(units, "GROSS_VALUE", gross_cents)
    if foreign_cents:
        add_amount_unit(
            units,
            "TAX",
            foreign_cents,
            foreign_currency=foreign_currency,
            foreign_amount=original_foreign,
            exchange_rate=f"{exchange_rate:.10f}",
        )
    if local_tax_cents:
        add_amount_unit(units, "TAX", local_tax_cents)


def normalize_transaction(transaction: etree._Element, audit: dict[str, str], pdf: dict[str, str] | None, updated_at: str) -> None:
    set_text(transaction, "date", f"{audit['event_date']}T00:00")
    set_text(transaction, "amount", str(cents(audit.get("normalized_net_cash_eur"))))
    set_text(transaction, "updatedAt", updated_at)
    clear = clear_units(transaction)
    add_pdf_units(clear, audit, pdf)
    source = audit.get("source_kind", "PDF")
    set_note(transaction, f"{MARKER}; Steuerjahr {audit['tax_year']}; Quelle {source}; Ref. {audit.get('reference_number', '')}")


def create_transaction(audit: dict[str, str], pdf: dict[str, str] | None, security_ref: str | None, updated_at: str) -> etree._Element:
    event_uuid = audit["event_uuid"]
    transaction = etree.Element("account-transaction")
    etree.SubElement(transaction, "uuid").text = str(uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-ai:normalized:{event_uuid}"))
    etree.SubElement(transaction, "date").text = f"{audit['event_date']}T00:00"
    etree.SubElement(transaction, "currencyCode").text = "EUR"
    etree.SubElement(transaction, "amount").text = str(cents(audit.get("normalized_net_cash_eur")))
    if security_ref:
        etree.SubElement(transaction, "security", reference=security_ref)
    quantity = audit.get("quantity", "")
    etree.SubElement(transaction, "shares").text = str(int(Decimal(quantity or "0") * SHARES_SCALE))
    units = etree.SubElement(transaction, "units")
    add_pdf_units(units, audit, pdf)
    note = f"{MARKER}; Steuerjahr {audit['tax_year']}; Quelle {audit.get('source_kind', '')}; Ref. {audit.get('reference_number', '')}"
    if audit.get("source_kind") == "ESTIMATE":
        note += "; Proxy aus dem vorherigen vollständigen Kalenderjahr"
    etree.SubElement(transaction, "note").text = note
    etree.SubElement(transaction, "updatedAt").text = updated_at
    etree.SubElement(transaction, "type").text = "DIVIDENDS"
    return transaction


def insert_chronologically(parent: etree._Element, node: etree._Element) -> None:
    date = node.findtext("date") or ""
    for index, child in enumerate(parent.findall("account-transaction")):
        if (child.findtext("date") or "") > date:
            parent.insert(index, node)
            return
    parent.append(node)


def matches_pdf(transaction: etree._Element, audit: dict[str, str], isin: str) -> bool:
    if audit.get("source_kind") != "PDF" or audit.get("isin", "") != isin:
        return False
    if Decimal(transaction.findtext("shares", "0")) / SHARES_SCALE != Decimal(audit.get("quantity", "0") or "0"):
        return False
    left = datetime.fromisoformat((transaction.findtext("date") or "")[:10])
    right = datetime.fromisoformat(audit["event_date"])
    return abs((left - right).days) <= 7


def validate(account_transactions: list[etree._Element], audit_rows: list[dict[str, str]]) -> dict[int, dict[str, int]]:
    expected: dict[int, dict[str, int]] = defaultdict(lambda: {"count": 0, "amount": 0, "foreign": 0, "local": 0})
    for row in audit_rows:
        year = int(row["tax_year"])
        if year not in TARGET_YEARS:
            continue
        expected[year]["count"] += 1
        expected[year]["amount"] += cents(row.get("normalized_net_cash_eur"))
        expected[year]["foreign"] += cents(row.get("actual_foreign_withholding_eur"))
        expected[year]["local"] += cents(row.get("normalized_capital_gains_tax_eur")) + cents(row.get("normalized_solidarity_surcharge_eur"))

    actual: dict[int, dict[str, int]] = defaultdict(lambda: {"count": 0, "amount": 0, "foreign": 0, "local": 0})
    for transaction in account_transactions:
        year = year_of(transaction)
        if year not in TARGET_YEARS:
            continue
        transaction_type = transaction.findtext("type") or ""
        if transaction_type in {"TAXES", "TAX_REFUND"}:
            raise ValueError(f"Nicht normalisierte Steuerbuchung verblieben: {transaction.findtext('uuid')}")
        if transaction_type != "DIVIDENDS":
            continue
        if not (transaction.findtext("note") or "").startswith(MARKER):
            raise ValueError(f"Unmarkierte Dividendenbuchung verblieben: {transaction.findtext('uuid')}")
        actual[year]["count"] += 1
        actual[year]["amount"] += int(transaction.findtext("amount") or "0")
        actual[year]["foreign"] += unit_total(transaction, "TAX", foreign=True)
        actual[year]["local"] += unit_total(transaction, "TAX", foreign=False)
    if dict(actual) != dict(expected):
        raise ValueError(f"Jahreswerte stimmen nicht: erwartet={dict(expected)} tatsächlich={dict(actual)}")
    return dict(actual)


def main() -> int:
    parser = argparse.ArgumentParser(description="Materialisiert normalisierte Dividenden/Steuern für 2024–2026.")
    parser.add_argument("--xml", type=Path, default=Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml"))
    parser.add_argument("--audit", type=Path, default=PROJECT_ROOT / "data" / "reports" / "smartbroker-portfolio-xml-steueranalyse.audit.csv")
    parser.add_argument("--dividend-csv", type=Path, default=PROJECT_ROOT / "data" / "extracts" / "smartbroker-dividende.csv")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    audit_all = parse_audit(args.audit)
    target_audit = [row for row in audit_all if int(row["tax_year"]) in TARGET_YEARS]
    pdf_audit = [row for row in audit_all if row.get("source_kind") == "PDF" and int(row["tax_year"]) in PDF_MATCH_YEARS]
    if not target_audit:
        raise SystemExit("Keine Auditzeilen für 2024–2026 gefunden.")
    pdf_rows = parse_pdf_rows(args.dividend_csv)

    parser_xml = etree.XMLParser(remove_blank_text=False)
    tree = etree.parse(str(args.xml), parser_xml)
    root = tree.getroot()
    account = next((node for node in root.findall(".//account") if node.findtext("uuid") == REFERENCE_ACCOUNT_UUID), None)
    if account is None or account.find("transactions") is None:
        raise SystemExit("Referenzkonto oder Transaktionsknoten nicht gefunden.")
    transactions_node = account.find("transactions")
    securities_node = root.find("securities")
    securities = list(securities_node.findall("security")) if securities_node is not None else []
    if securities_node is None:
        raise SystemExit("Sicherheitsknoten nicht gefunden.")
    securities = ensure_missing_securities(securities_node, securities, target_audit, pdf_rows)
    security_refs = security_references(securities)
    direct_transactions = list(transactions_node.findall("account-transaction"))
    if any((transaction.findtext("note") or "").startswith(MARKER) and year_of(transaction) in TARGET_YEARS for transaction in direct_transactions):
        raise SystemExit("Die XML enthält bereits normalisierte 2024–2026-Dividenden; Abbruch gegen Doppelmaterialisierung.")

    existing_target = [transaction for transaction in direct_transactions if year_of(transaction) in TARGET_YEARS and transaction.findtext("type") == "DIVIDENDS"]
    consumed_pdf: set[str] = set()
    removed_value_date_duplicates = 0
    updated_existing = 0
    updated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    for transaction in existing_target:
        isin = resolve_isin(transaction, securities)
        match = next((row for row in pdf_audit if matches_pdf(transaction, row, isin)), None)
        if match is None:
            row = next((candidate for candidate in target_audit if candidate.get("source_kind") == "XML" and candidate.get("event_uuid") == transaction.findtext("uuid")), None)
            if row is None:
                raise ValueError(f"Keine Auditzeile für bestehende Dividende {transaction.findtext('uuid')}")
            normalize_transaction(transaction, row, None, updated_at)
            updated_existing += 1
        elif int(match["tax_year"]) < 2024:
            transactions_node.remove(transaction)
            consumed_pdf.add(match.get("reference_number", ""))
            removed_value_date_duplicates += 1
        else:
            normalize_transaction(transaction, match, pdf_rows.get(match.get("reference_number", "")), updated_at)
            consumed_pdf.add(match.get("reference_number", ""))
            updated_existing += 1

    for row in target_audit:
        if row.get("source_kind") != "PDF":
            continue
        reference = row.get("reference_number", "")
        if reference in consumed_pdf:
            continue
        security_ref = security_refs.get(row.get("isin", ""))
        if not security_ref:
            raise ValueError(f"ISIN nicht in XML gefunden: {row.get('isin', '')}")
        insert_chronologically(transactions_node, create_transaction(row, pdf_rows.get(reference), security_ref, updated_at))

    for row in target_audit:
        if row.get("source_kind") == "ESTIMATE":
            insert_chronologically(transactions_node, create_transaction(row, None, None, updated_at))

    removed_taxes = 0
    for transaction in list(transactions_node.findall("account-transaction")):
        if year_of(transaction) in TARGET_YEARS and transaction.findtext("type") in {"TAXES", "TAX_REFUND"}:
            transactions_node.remove(transaction)
            removed_taxes += 1

    result = validate(list(transactions_node.findall("account-transaction")), target_audit)
    if args.dry_run:
        for year in sorted(result):
            row = result[year]
            print(f"{year}: {row['count']} Dividenden, netto {money_text(row['amount'])} EUR, Quellensteuer {money_text(row['foreign'])} EUR, deutsche Steuer {money_text(row['local'])} EUR")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = args.xml.with_name(f"{args.xml.name}.before-normalized-dividend-tax-2024-2026-{stamp}.bak")
    shutil.copy2(args.xml, backup)
    with tempfile.NamedTemporaryFile(prefix=args.xml.name + ".", suffix=".tmp", dir=args.xml.parent, delete=False) as handle:
        temp_path = Path(handle.name)
    try:
        tree.write(str(temp_path), encoding="utf-8", xml_declaration=False, pretty_print=False)
        temp_path.replace(args.xml)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    verification = etree.parse(str(args.xml), parser_xml)
    verification_account = next(node for node in verification.getroot().findall(".//account") if node.findtext("uuid") == REFERENCE_ACCOUNT_UUID)
    verified = validate(list(verification_account.find("transactions").findall("account-transaction")), target_audit)
    print(f"XML: {args.xml}")
    print(f"Backup: {backup}")
    print(f"Aktualisierte bestehende Dividenden: {updated_existing}")
    print(f"Entfernte Valutatags-Duplikate: {removed_value_date_duplicates}")
    print(f"Entfernte TAXES/TAX_REFUND: {removed_taxes}")
    for year in sorted(verified):
        row = verified[year]
        print(f"{year}: {row['count']} Dividenden, netto {money_text(row['amount'])} EUR, Quellensteuer {money_text(row['foreign'])} EUR, deutsche Steuer {money_text(row['local'])} EUR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
