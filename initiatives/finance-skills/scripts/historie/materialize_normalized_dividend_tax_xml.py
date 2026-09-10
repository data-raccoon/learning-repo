"""Materialize the normalized dividend/tax analysis into Portfolio Performance XML.

The analysis CSV is authoritative for normalized dividend cash, foreign tax,
fees, and the fair German tax allocation. The source XML is backed up before
being replaced. Only direct account transactions from 2019 through 2023 are
materialized; portfolio transactions and all other years remain untouched.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import tempfile
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from re import search

from lxml import etree


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TARGET_YEARS = set(range(2019, 2024))
REFERENCE_ACCOUNT_UUID = "e6e78370-2e56-434b-8e42-a124027c16bd"
MARKER = "Normalisierte Dividende"
MONEY_QUANTUM = Decimal("0.01")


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


def resolve_security_isin(transaction: etree._Element, securities: list[etree._Element]) -> str:
    security = transaction.find("security")
    if security is None:
        return ""
    match = search(r"security(?:\[(\d+)\])?$", security.get("reference", ""))
    if not match:
        return ""
    index = int(match.group(1) or "1") - 1
    if not 0 <= index < len(securities):
        return ""
    return securities[index].findtext("isin") or ""


def read_audit(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    return [
        row
        for row in rows
        if row.get("event_type", "").startswith("DIVIDENDS")
        and int(row.get("tax_year", "0")) in TARGET_YEARS
    ]


def read_pdf_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    return {
        row.get("reference_number", "") or row.get("transaction_number", ""): row
        for row in rows
        if row.get("reference_number", "") or row.get("transaction_number", "")
    }


def normalized_amount(row: dict[str, str]) -> int:
    return cents(row.get("normalized_net_cash_eur"))


def set_text(parent: etree._Element, tag: str, value: str) -> etree._Element:
    child = parent.find(tag)
    if child is None:
        child = etree.Element(tag)
        parent.append(child)
    child.text = value
    return child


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


def ensure_gross_unit(transaction: etree._Element, gross_cents: int) -> None:
    if unit_total(transaction, "GROSS_VALUE") == gross_cents:
        return
    units = transaction.find("units")
    if units is None:
        units = etree.Element("units")
        updated_at = transaction.find("updatedAt")
        if updated_at is None:
            transaction.append(units)
        else:
            transaction.insert(transaction.index(updated_at), units)
    for unit in list(units.findall("unit")):
        if unit.get("type") == "GROSS_VALUE":
            units.remove(unit)
    unit = etree.Element("unit", type="GROSS_VALUE")
    etree.SubElement(unit, "amount", currency="EUR", amount=str(gross_cents))
    units.append(unit)


def normalize_existing(
    transaction: etree._Element,
    row: dict[str, str],
    updated_at: str,
) -> None:
    expected_gross = cents(row.get("gross_amount_eur"))
    expected_foreign = cents(row.get("actual_foreign_withholding_eur"))
    expected_fees = cents(row.get("fees_eur"))
    expected_local_tax = cents(row.get("normalized_capital_gains_tax_eur")) + cents(
        row.get("normalized_solidarity_surcharge_eur")
    )
    if unit_total(transaction, "TAX", foreign=True) != expected_foreign:
        raise ValueError(
            f"Quellensteuer stimmt nicht für {transaction.findtext('uuid')}: "
            f"XML={unit_total(transaction, 'TAX', foreign=True)} Audit={expected_foreign}"
        )
    if unit_total(transaction, "FEE") != expected_fees:
        raise ValueError(
            f"Gebühren stimmen nicht für {transaction.findtext('uuid')}: "
            f"XML={unit_total(transaction, 'FEE')} Audit={expected_fees}"
        )
    if unit_total(transaction, "GROSS_VALUE") not in (0, expected_gross):
        raise ValueError(
            f"Bruttowert stimmt nicht für {transaction.findtext('uuid')}: "
            f"XML={unit_total(transaction, 'GROSS_VALUE')} Audit={expected_gross}"
        )

    units = transaction.find("units")
    if units is None:
        units = etree.Element("units")
        updated_node = transaction.find("updatedAt")
        if updated_node is None:
            transaction.append(units)
        else:
            transaction.insert(transaction.index(updated_node), units)
    original_units = list(units.findall("unit"))
    foreign_tax_units = [unit for unit in original_units if unit.get("type") == "TAX" and (unit.find("forex") is not None or unit.find("exchangeRate") is not None)]
    non_tax_units = [unit for unit in original_units if unit.get("type") != "TAX"]
    for unit in original_units:
        units.remove(unit)
    for unit in non_tax_units:
        units.append(unit)
    for unit in foreign_tax_units:
        units.append(unit)
    if expected_local_tax:
        local_unit = etree.Element("unit", type="TAX")
        etree.SubElement(local_unit, "amount", currency="EUR", amount=str(expected_local_tax))
        units.append(local_unit)
    ensure_gross_unit(transaction, expected_gross)
    set_text(transaction, "amount", str(normalized_amount(row)))
    set_text(transaction, "updatedAt", updated_at)
    set_note(
        transaction,
        f"{MARKER}; Steuerjahr {row['tax_year']}; Quelle {row.get('source_kind', 'XML')}; Ref. {row.get('reference_number', '')}",
    )


def security_reference_by_isin(securities: list[etree._Element]) -> dict[str, str]:
    result: dict[str, str] = {}
    for index, security in enumerate(securities, start=1):
        isin = security.findtext("isin") or ""
        if isin:
            result[isin] = f"../../../../../securities/security[{index}]" if index != 1 else "../../../../../securities/security"
    return result


def add_amount_unit(parent: etree._Element, unit_type: str, amount_cents: int, *, foreign_currency: str | None = None, foreign_amount: int | None = None, exchange_rate: str | None = None) -> None:
    unit = etree.SubElement(parent, "unit", type=unit_type)
    etree.SubElement(unit, "amount", currency="EUR", amount=str(amount_cents))
    if foreign_currency is not None:
        etree.SubElement(unit, "forex", currency=foreign_currency, amount=str(foreign_amount if foreign_amount is not None else amount_cents))
        etree.SubElement(unit, "exchangeRate").text = exchange_rate or "1.0000000000"


def create_synthetic_transaction(
    row: dict[str, str],
    pdf_row: dict[str, str] | None,
    security_reference: str | None,
    updated_at: str,
) -> etree._Element:
    event_uuid = row["event_uuid"]
    tx_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-ai:normalized:{event_uuid}"))
    transaction = etree.Element("account-transaction")
    etree.SubElement(transaction, "uuid").text = tx_uuid
    etree.SubElement(transaction, "date").text = f"{row['event_date']}T00:00"
    etree.SubElement(transaction, "currencyCode").text = "EUR"
    etree.SubElement(transaction, "amount").text = str(normalized_amount(row))
    if security_reference:
        etree.SubElement(transaction, "security", reference=security_reference)
    etree.SubElement(transaction, "shares").text = str(int(Decimal(row.get("quantity", "0") or "0") * Decimal("100000000")))
    units = etree.SubElement(transaction, "units")
    gross_cents = cents(row.get("gross_amount_eur"))
    add_amount_unit(units, "GROSS_VALUE", gross_cents)

    foreign_cents = cents(row.get("actual_foreign_withholding_eur"))
    if foreign_cents:
        if pdf_row:
            foreign_currency = pdf_row.get("conversion_to_currency") or "EUR"
            conversion_rate = Decimal(pdf_row.get("conversion_rate", "1") or "1")
            exchange_rate = (Decimal("1") / conversion_rate).quantize(Decimal("0.0000000001"), rounding=ROUND_HALF_UP)
            foreign_amount = int((Decimal(foreign_cents) * conversion_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            add_amount_unit(
                units,
                "TAX",
                foreign_cents,
                foreign_currency=foreign_currency,
                foreign_amount=foreign_amount,
                exchange_rate=f"{exchange_rate:.10f}",
            )
        else:
            add_amount_unit(units, "TAX", foreign_cents, foreign_currency="EUR", foreign_amount=foreign_cents)

    local_tax = cents(row.get("normalized_capital_gains_tax_eur")) + cents(row.get("normalized_solidarity_surcharge_eur"))
    if local_tax:
        add_amount_unit(units, "TAX", local_tax)
    note = f"{MARKER}; Steuerjahr {row['tax_year']}; Quelle {row.get('source_kind', '')}; Ref. {row.get('reference_number', '')}"
    if row.get("source_kind") == "ESTIMATE":
        note += "; aggregierter Proxy aus dem Folgejahr"
    etree.SubElement(transaction, "note").text = note
    etree.SubElement(transaction, "updatedAt").text = updated_at
    etree.SubElement(transaction, "type").text = "DIVIDENDS"
    return transaction


def insert_chronologically(parent: etree._Element, transaction: etree._Element) -> None:
    date = transaction.findtext("date") or ""
    for index, child in enumerate(parent.findall("account-transaction")):
        if (child.findtext("date") or "") > date:
            parent.insert(index, transaction)
            return
    parent.append(transaction)


def validate_result(account_transactions: list[etree._Element], audit_rows: list[dict[str, str]]) -> dict[int, dict[str, int]]:
    expected_by_year: dict[int, dict[str, int]] = defaultdict(lambda: {"count": 0, "amount": 0, "foreign": 0, "local": 0})
    for row in audit_rows:
        year = int(row["tax_year"])
        expected_by_year[year]["count"] += 1
        expected_by_year[year]["amount"] += normalized_amount(row)
        expected_by_year[year]["foreign"] += cents(row.get("actual_foreign_withholding_eur"))
        expected_by_year[year]["local"] += cents(row.get("normalized_capital_gains_tax_eur")) + cents(row.get("normalized_solidarity_surcharge_eur"))

    actual_by_year: dict[int, dict[str, int]] = defaultdict(lambda: {"count": 0, "amount": 0, "foreign": 0, "local": 0})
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
        actual_by_year[year]["count"] += 1
        actual_by_year[year]["amount"] += int(transaction.findtext("amount") or "0")
        actual_by_year[year]["foreign"] += unit_total(transaction, "TAX", foreign=True)
        actual_by_year[year]["local"] += unit_total(transaction, "TAX", foreign=False)

    if actual_by_year != expected_by_year:
        raise ValueError(f"Normalisierte Jahreswerte stimmen nicht: erwartet={dict(expected_by_year)} tatsächlich={dict(actual_by_year)}")
    return dict(actual_by_year)


def main() -> int:
    parser = argparse.ArgumentParser(description="Materialisiert normalisierte Dividenden und Steuern in Portfolio-AI.xml.")
    parser.add_argument("--xml", type=Path, default=Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml"))
    parser.add_argument("--audit", type=Path, default=PROJECT_ROOT / "data" / "reports" / "smartbroker-portfolio-xml-steueranalyse.audit.csv")
    parser.add_argument("--dividend-csv", type=Path, default=PROJECT_ROOT / "data" / "extracts" / "smartbroker-dividende.csv")
    args = parser.parse_args()

    if not args.xml.is_file():
        raise SystemExit(f"XML nicht gefunden: {args.xml}")
    audit_rows = read_audit(args.audit)
    if not audit_rows:
        raise SystemExit("Keine Dividenden-Auditzeilen für 2019–2023 gefunden.")
    pdf_rows = read_pdf_rows(args.dividend_csv)

    parser_xml = etree.XMLParser(remove_blank_text=False)
    tree = etree.parse(str(args.xml), parser_xml)
    root = tree.getroot()
    account = next((node for node in root.findall(".//account") if node.findtext("uuid") == REFERENCE_ACCOUNT_UUID), None)
    if account is None:
        raise SystemExit("Referenzkonto nicht gefunden.")
    transactions_node = account.find("transactions")
    if transactions_node is None:
        raise SystemExit("Transaktionsknoten des Referenzkontos nicht gefunden.")
    securities_node = root.find("securities")
    securities = list(securities_node.findall("security")) if securities_node is not None else []
    security_refs = security_reference_by_isin(securities)
    direct_transactions = list(transactions_node.findall("account-transaction"))
    if any((transaction.findtext("note") or "").startswith(MARKER) for transaction in direct_transactions):
        raise SystemExit("Die XML enthält bereits normalisierte Dividendenbuchungen; Abbruch gegen Doppelmaterialisierung.")

    audit_by_uuid = {row["event_uuid"]: row for row in audit_rows if row.get("source_kind") == "XML"}
    pdf_audit = [row for row in audit_rows if row.get("source_kind") == "PDF"]
    estimate_rows = [row for row in audit_rows if row.get("source_kind") == "ESTIMATE"]
    raw_dividends = [
        transaction
        for transaction in direct_transactions
        if transaction.findtext("type") == "DIVIDENDS" and year_of(transaction) in TARGET_YEARS
    ]
    raw_by_uuid = {transaction.findtext("uuid"): transaction for transaction in raw_dividends}
    consumed_pdf_refs: set[str] = set()
    updated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    for transaction in raw_dividends:
        event_uuid = transaction.findtext("uuid") or ""
        row = audit_by_uuid.get(event_uuid)
        if row is None:
            raw_date = (transaction.findtext("date") or "")[:10]
            raw_isin = resolve_security_isin(transaction, securities)
            raw_gross = unit_total(transaction, "GROSS_VALUE") or int(transaction.findtext("amount") or "0") + unit_total(transaction, "TAX") + unit_total(transaction, "FEE")
            row = next(
                (
                    candidate
                    for candidate in pdf_audit
                    if candidate.get("event_date") == raw_date
                    and candidate.get("isin", "") == raw_isin
                    and abs(cents(candidate.get("gross_amount_eur")) - raw_gross) <= 1
                    and candidate.get("reference_number") not in consumed_pdf_refs
                ),
                None,
            )
            if row is None:
                raise ValueError(f"Keine normalisierte Auditzeile für Dividende {event_uuid}")
            consumed_pdf_refs.add(row.get("reference_number", ""))
        normalize_existing(transaction, row, updated_at)

    expected_xml_count = sum(row.get("source_kind") == "XML" for row in audit_rows)
    if len(raw_dividends) - len(consumed_pdf_refs) != expected_xml_count:
        raise ValueError(f"XML-Dividendenbestand passt nicht zum Audit: roh={len(raw_dividends)} PDF-Ersetzungen={len(consumed_pdf_refs)} Audit-XML={expected_xml_count}")

    for row in pdf_audit:
        reference = row.get("reference_number", "")
        if reference in consumed_pdf_refs:
            continue
        security_reference = security_refs.get(row.get("isin", ""))
        if not security_reference:
            raise ValueError(f"ISIN nicht in XML gefunden: {row.get('isin', '')}")
        transaction = create_synthetic_transaction(row, pdf_rows.get(reference), security_reference, updated_at)
        insert_chronologically(transactions_node, transaction)

    for row in estimate_rows:
        transaction = create_synthetic_transaction(row, None, None, updated_at)
        insert_chronologically(transactions_node, transaction)

    removed_tax_transactions = 0
    for transaction in list(transactions_node.findall("account-transaction")):
        if year_of(transaction) in TARGET_YEARS and (transaction.findtext("type") or "") in {"TAXES", "TAX_REFUND"}:
            transactions_node.remove(transaction)
            removed_tax_transactions += 1

    before_non_target = sorted(
        tuple(transaction.findtext(tag) or "" for tag in ("uuid", "type", "date", "amount"))
        for transaction in direct_transactions
        if year_of(transaction) not in TARGET_YEARS
    )
    after_non_target = sorted(
        tuple(transaction.findtext(tag) or "" for tag in ("uuid", "type", "date", "amount"))
        for transaction in transactions_node.findall("account-transaction")
        if year_of(transaction) not in TARGET_YEARS
    )
    if before_non_target != after_non_target:
        raise ValueError("Transaktionen außerhalb 2019–2023 wurden unerwartet verändert.")

    final_transactions = list(transactions_node.findall("account-transaction"))
    summary = validate_result(final_transactions, audit_rows)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = args.xml.with_name(f"{args.xml.name}.before-normalized-dividend-tax-{stamp}.bak")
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
    verification_account = next((node for node in verification.getroot().findall(".//account") if node.findtext("uuid") == REFERENCE_ACCOUNT_UUID), None)
    if verification_account is None:
        raise ValueError("Verifikation fehlgeschlagen: Referenzkonto fehlt.")
    verified = validate_result(list(verification_account.find("transactions").findall("account-transaction")), audit_rows)
    print(f"XML: {args.xml}")
    print(f"Backup: {backup}")
    print(f"Entfernte TAXES/TAX_REFUND: {removed_tax_transactions}")
    for year in sorted(verified):
        item = verified[year]
        print(f"{year}: {item['count']} Dividenden, netto {money_text(item['amount'])} EUR, Quellensteuer {money_text(item['foreign'])} EUR, deutsche Steuer {money_text(item['local'])} EUR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
