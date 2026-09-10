"""Add missing Smartbroker purchases and sales to a Portfolio Performance XML.

The extractor CSVs are treated as source records. Existing portfolio
transactions are matched by type, execution date, ISIN, quantity, and amount;
only unmatched trades from 2023 onward are added. Purchases also receive the
normalization portfolio's virtual funding deposit. Portfolio Performance stores
the account side of a buy/sell entry inline in the portfolio transaction and
keeps a reference node in the account transaction list. Both sides are needed:
without the reference node, the cash transaction is not shown in the account.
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


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PORTFOLIO_UUID = "ee75e63f-eaaf-4e55-aa5d-cc1809482e7b"
REFERENCE_ACCOUNT_UUID = "e6e78370-2e56-434b-8e42-a124027c16bd"
START_DATE = "2023-01-01"
MONEY_QUANTUM = Decimal("0.01")
SHARES_SCALE = Decimal("100000000")


def cents(value: str | None) -> int:
    if not value:
        return 0
    return int((Decimal(value.replace(",", ".")) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def shares(value: str) -> int:
    return int((Decimal(value.replace(",", ".")) * SHARES_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def transaction_key(transaction_type: str, date: str, isin: str, quantity: str, amount_cents: int) -> tuple[str, str, str, int, int]:
    return transaction_type, date[:10], isin, shares(quantity), amount_cents


def resolve_isin(transaction: etree._Element, securities: list[etree._Element]) -> str:
    security = transaction.find("security")
    if security is None:
        return ""
    match = search(r"security(?:\[(\d+)\])?$", security.get("reference", ""))
    if not match:
        return ""
    index = int(match.group(1) or "1") - 1
    return securities[index].findtext("isin") if 0 <= index < len(securities) else ""


def security_index_by_isin(securities: list[etree._Element]) -> dict[str, int]:
    return {
        security.findtext("isin"): index
        for index, security in enumerate(securities, start=1)
        if security.findtext("isin")
    }


def replace_security_index(reference: str, index: int) -> str:
    suffix = "" if index == 1 else f"[{index}]"
    return sub(r"security(?:\[\d+\])?$", f"security{suffix}", reference)


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def source_trades(purchase_csv: Path, sale_csv: Path) -> list[dict[str, str]]:
    purchases = [
        row
        for row in read_rows(purchase_csv)
        if row.get("transaction_type") == "Kauf" and row.get("execution_date", "") >= START_DATE
    ]
    sales = [
        row
        for row in read_rows(purchase_csv)
        if row.get("transaction_type") == "Verkauf" and row.get("execution_date", "") >= START_DATE
    ]
    profit_sales = [
        row
        for row in read_rows(sale_csv)
        if row.get("event_type") == "Verkaufsgewinn" and row.get("execution_date", "") >= START_DATE
    ]
    profit_by_key = {
        (row.get("execution_date", ""), row.get("isin", ""), row.get("quantity", "")): row
        for row in profit_sales
    }
    enriched_sales: list[dict[str, str]] = []
    for row in sales:
        enriched_sales.append({**row, **profit_by_key.get((row.get("execution_date", ""), row.get("isin", ""), row.get("quantity", "")), {})})
    for row in profit_sales:
        key = (row.get("execution_date", ""), row.get("isin", ""), row.get("quantity", ""))
        if not any((sale.get("execution_date", ""), sale.get("isin", ""), sale.get("quantity", "")) == key for sale in enriched_sales):
            enriched_sales.append(row)
    return purchases + enriched_sales


def set_text(parent: etree._Element, tag: str, value: str) -> etree._Element:
    node = parent.find(tag)
    if node is None:
        node = etree.Element(tag)
        parent.append(node)
    node.text = value
    return node


def update_security(transaction: etree._Element, security_index: int) -> None:
    security = transaction.find("security")
    if security is not None:
        security.set("reference", replace_security_index(security.get("reference", ""), security_index))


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


def add_unit(units: etree._Element, unit_type: str, amount_cents: int) -> None:
    unit = etree.SubElement(units, "unit", type=unit_type)
    etree.SubElement(unit, "amount", currency="EUR", amount=str(amount_cents))
    if unit_type in {"GROSS_VALUE", "TAX"}:
        # Portfolio Performance expects forex data on these units when it
        # calculates the transaction. The source records these values in the
        # EUR settlement currency, so the explicit rate is one.
        etree.SubElement(unit, "forex", currency="EUR", amount=str(amount_cents))
        etree.SubElement(unit, "exchangeRate").text = "1.0000000000"


def update_nested_account_transaction(transaction: etree._Element, row: dict[str, str], transaction_type: str, account_security_index: int, account_uuid: str, updated_at: str) -> None:
    nested = transaction.find("./crossEntry/accountTransaction")
    if nested is None:
        raise ValueError("Vorlage ohne verschachtelte accountTransaction gefunden.")
    set_text(nested, "uuid", account_uuid)
    set_text(nested, "date", f"{row['execution_date']}T00:00")
    set_text(nested, "currencyCode", row.get("settlement_currency") or "EUR")
    set_text(nested, "amount", str(cents(row.get("settlement_amount"))))
    set_text(nested, "shares", "0")
    set_text(nested, "updatedAt", updated_at)
    set_text(nested, "type", transaction_type)
    update_security(nested, account_security_index)


def build_transaction(row: dict[str, str], template: etree._Element, security_index: int, account_security_index: int, updated_at: str) -> tuple[etree._Element, str]:
    transaction_type = "BUY" if row.get("transaction_type") == "Kauf" else "SELL"
    source_key = "|".join(row.get(field, "") for field in ("source_file", "execution_date", "isin", "quantity", "settlement_amount", "transaction_type", "event_type"))
    transaction_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-ai:trade:{source_key}"))
    account_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-ai:trade-account:{source_key}"))
    transaction = deepcopy(template)
    set_text(transaction, "uuid", transaction_uuid)
    set_text(transaction, "date", f"{row['execution_date']}T00:00")
    set_text(transaction, "currencyCode", row.get("settlement_currency") or "EUR")
    set_text(transaction, "amount", str(cents(row.get("settlement_amount"))))
    set_text(transaction, "shares", str(shares(row.get("quantity", "0"))))
    set_text(transaction, "updatedAt", updated_at)
    set_text(transaction, "type", transaction_type)
    update_security(transaction, security_index)
    units = clear_units(transaction)
    if transaction_type == "BUY":
        fee = cents(row.get("fees_total"))
        if fee:
            add_unit(units, "FEE", fee)
    else:
        gross = cents(row.get("sale_proceeds_total"))
        tax = cents(row.get("capital_gains_tax")) + cents(row.get("solidarity_surcharge"))
        if gross:
            add_unit(units, "GROSS_VALUE", gross)
        if tax:
            add_unit(units, "TAX", tax)
        if gross and tax and gross - tax != cents(row.get("settlement_amount")):
            raise ValueError(
                f"Verkaufssumme stimmt nicht für {row.get('isin')} {row.get('execution_date')}: "
                f"Brutto {gross} - Steuer {tax} != Settlement {cents(row.get('settlement_amount'))}"
            )
    update_nested_account_transaction(transaction, row, transaction_type, account_security_index, account_uuid, updated_at)
    return transaction, transaction_uuid


def build_deposit(row: dict[str, str], buy_uuid: str, template: etree._Element, updated_at: str) -> etree._Element:
    deposit = deepcopy(template)
    source_key = "|".join(row.get(field, "") for field in ("source_file", "execution_date", "isin", "quantity", "settlement_amount"))
    deposit_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-ai:virtual-deposit:{source_key}"))
    set_text(deposit, "uuid", deposit_uuid)
    set_text(deposit, "date", f"{row['execution_date']}T00:00")
    set_text(deposit, "currencyCode", row.get("settlement_currency") or "EUR")
    set_text(deposit, "amount", str(cents(row.get("settlement_amount"))))
    set_text(deposit, "shares", "0")
    set_text(deposit, "note", f"Virtuelle Minimalfinanzierung Kauf {buy_uuid}")
    set_text(deposit, "updatedAt", updated_at)
    set_text(deposit, "type", "DEPOSIT")
    return deposit


def insert_chronologically(parent: etree._Element, tag: str, node: etree._Element) -> None:
    date = node.findtext("date") or ""
    children = parent.findall(tag)
    for index, child in enumerate(children):
        if (child.findtext("date") or "") > date:
            parent.insert(parent.index(child), node)
            return
    parent.append(node)


def resolve_reference(node: etree._Element, reference: str) -> etree._Element | None:
    current = node
    for part in reference.split("/"):
        if part == "..":
            current = current.getparent()
        elif part:
            current = current.find(part)
        if current is None:
            return None
    return current


def relative_reference_from_node(node: etree._Element, target: etree._Element) -> str:
    """Build an XStream-style reference from *node* to a descendant target."""
    ancestor = node.getparent()
    if ancestor is None:
        raise ValueError("Referenzknoten ist noch nicht im XML-Baum verankert.")

    segments: list[str] = []
    current = target
    while current is not ancestor:
        parent = current.getparent()
        if parent is None:
            raise ValueError("Ziel der Kontotransaktionsreferenz liegt nicht im erwarteten XML-Baum.")
        position = parent.index(current)
        same_tag_index = sum(child.tag == current.tag for child in parent[: position + 1])
        suffix = f"[{same_tag_index}]" if same_tag_index > 1 else ""
        segments.append(f"{current.tag}{suffix}")
        current = parent

    return "../" + "/".join(reversed(segments))


def referenced_account_transaction_uuids(account_transactions_node: etree._Element) -> set[str]:
    """Return inline account-transaction UUIDs exposed in the account list."""
    result: set[str] = set()
    for node in account_transactions_node.findall("account-transaction"):
        reference = node.get("reference")
        if not reference:
            continue
        target = resolve_reference(node, reference)
        if target is not None and target.tag == "accountTransaction":
            target_uuid = target.findtext("uuid")
            if target_uuid:
                result.add(target_uuid)
    return result


def count_unlinked_account_transactions(
    account_transactions_node: etree._Element,
    portfolio_transactions_node: etree._Element,
) -> int:
    referenced = referenced_account_transaction_uuids(account_transactions_node)
    return sum(
        1
        for transaction in portfolio_transactions_node.findall("portfolio-transaction")
        if transaction.findtext("type") in {"BUY", "SELL"}
        and transaction.find("./crossEntry/accountTransaction") is not None
        and transaction.findtext("./crossEntry/accountTransaction/uuid") not in referenced
    )


def append_missing_account_transaction_references(
    account_transactions_node: etree._Element,
    portfolio_transactions_node: etree._Element,
) -> int:
    """Expose inline buy/sell account legs in the account transaction list."""
    referenced = referenced_account_transaction_uuids(account_transactions_node)
    added = 0
    for transaction in portfolio_transactions_node.findall("portfolio-transaction"):
        if transaction.findtext("type") not in {"BUY", "SELL"}:
            continue
        nested = transaction.find("./crossEntry/accountTransaction")
        if nested is None:
            continue
        account_uuid = nested.findtext("uuid")
        if not account_uuid or account_uuid in referenced:
            continue

        reference_node = etree.Element("account-transaction")
        account_transactions_node.append(reference_node)
        reference_node.set("reference", relative_reference_from_node(reference_node, nested))
        reference_node.tail = "\n        "
        referenced.add(account_uuid)
        added += 1
    return added


def build_existing_keys(portfolio_transactions: list[etree._Element], securities: list[etree._Element]) -> set[tuple[str, str, str, int, int]]:
    keys: set[tuple[str, str, str, int, int]] = set()
    for transaction in portfolio_transactions:
        transaction_type = transaction.findtext("type") or ""
        if transaction_type not in {"BUY", "SELL"}:
            continue
        date = transaction.findtext("date") or ""
        isin = resolve_isin(transaction, securities)
        quantity = transaction.findtext("shares") or "0"
        amount = int(transaction.findtext("amount") or "0")
        keys.add((transaction_type, date[:10], isin, int(quantity), amount))
    return keys


def matches_existing_trade(row: dict[str, str], existing_keys: set[tuple[str, str, str, int, int]]) -> bool:
    transaction_type = "BUY" if row.get("transaction_type") == "Kauf" else "SELL"
    amount = cents(row.get("settlement_amount"))
    quantity = shares(row.get("quantity", "0"))
    candidate_dates = {row.get("execution_date", "")[:10]}
    if row.get("transaction_type") == "Kauf" and row.get("order_date"):
        candidate_dates.add(row["order_date"][:10])
    exact_match = any((transaction_type, date, row.get("isin", ""), quantity, amount) in existing_keys for date in candidate_dates)
    if exact_match:
        return True
    # A prior import used the order date and a slightly different settlement
    # amount for one 2023 purchase. Same type, ISIN, quantity, and order/execution
    # day still identify the source trade; do not create a duplicate booking.
    return any(
        any(existing[:4] == (transaction_type, date, row.get("isin", ""), quantity) for existing in existing_keys)
        for date in candidate_dates
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Ergänzt fehlende Käufe und Verkäufe ab 2023 in Portfolio-AI.xml.")
    parser.add_argument("--xml", type=Path, default=Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml"))
    parser.add_argument("--purchase-csv", type=Path, default=PROJECT_ROOT / "data" / "extracts" / "smartbroker-wertpapierkauf.csv")
    parser.add_argument("--sale-csv", type=Path, default=PROJECT_ROOT / "data" / "extracts" / "smartbroker-verkaufsgewinn.csv")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    parser_xml = etree.XMLParser(remove_blank_text=False)
    tree = etree.parse(str(args.xml), parser_xml)
    root = tree.getroot()
    portfolio = next((node for node in root.findall(".//portfolio") if node.findtext("uuid") == PORTFOLIO_UUID), None)
    account = next((node for node in root.findall(".//account") if node.findtext("uuid") == REFERENCE_ACCOUNT_UUID), None)
    if portfolio is None or account is None:
        raise SystemExit("Portfolio oder Referenzkonto nicht gefunden.")
    portfolio_transactions_node = portfolio.find("transactions")
    account_transactions_node = account.find("transactions")
    if portfolio_transactions_node is None or account_transactions_node is None:
        raise SystemExit("Transaktionsknoten nicht gefunden.")
    securities_node = root.find("securities")
    securities = list(securities_node.findall("security")) if securities_node is not None else []
    security_indices = security_index_by_isin(securities)
    portfolio_transactions = list(portfolio_transactions_node.findall("portfolio-transaction"))
    existing_keys = build_existing_keys(portfolio_transactions, securities)
    trades = source_trades(args.purchase_csv, args.sale_csv)
    templates = {
        "BUY": next((transaction for transaction in portfolio_transactions if transaction.findtext("type") == "BUY" and transaction.find("./crossEntry/accountTransaction/security") is not None), None),
        "SELL": next((transaction for transaction in portfolio_transactions if transaction.findtext("type") == "SELL" and transaction.find("./crossEntry/accountTransaction/security") is not None), None),
    }
    deposit_template = next(
        (
            transaction
            for transaction in account_transactions_node.findall("account-transaction")
            if transaction.findtext("type") == "DEPOSIT"
            and (transaction.findtext("note") or "").startswith(
                ("Virtuelle Vorfinanzierung", "Virtuelle Minimalfinanzierung")
            )
        ),
        None,
    )
    if templates["BUY"] is None or templates["SELL"] is None or deposit_template is None:
        raise SystemExit("Vorlagen für BUY, SELL oder virtuelle Einzahlung fehlen.")

    updated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    missing: list[dict[str, str]] = []
    for row in trades:
        if not matches_existing_trade(row, existing_keys):
            missing.append(row)
    unlinked_account_transactions = count_unlinked_account_transactions(
        account_transactions_node,
        portfolio_transactions_node,
    )

    counts = defaultdict(int)
    for row in missing:
        counts["BUY" if row.get("transaction_type") == "Kauf" else "SELL"] += 1
    print(f"Quelltrades ab 2023: {len(trades)}")
    print(f"Bereits vorhanden: {len(trades) - len(missing)}")
    print(f"Fehlend: {len(missing)} (BUY {counts['BUY']}, SELL {counts['SELL']})")
    print(f"Nicht im Referenzkonto verknuepfte Kauf-/Verkaufsbuchungen: {unlinked_account_transactions}")
    for row in sorted(missing, key=lambda item: (item.get("execution_date", ""), item.get("isin", ""))):
        kind = "BUY" if row.get("transaction_type") == "Kauf" else "SELL"
        print(f"{kind} {row.get('execution_date')} {row.get('isin')} Stück {row.get('quantity')} Settlement {row.get('settlement_amount')}")
    if args.dry_run:
        return 0
    if not missing and not unlinked_account_transactions:
        print("Keine Änderungen erforderlich.")
        return 0

    original_fingerprint = sorted(
        (transaction.findtext("uuid") or "", transaction.findtext("type") or "", transaction.findtext("date") or "", transaction.findtext("amount") or "", transaction.findtext("shares") or "")
        for transaction in portfolio_transactions
    )
    for row in sorted(missing, key=lambda item: (item.get("execution_date", ""), item.get("isin", ""))):
        isin = row.get("isin", "")
        if isin not in security_indices:
            raise ValueError(f"ISIN nicht in XML gefunden: {isin}")
        kind = "BUY" if row.get("transaction_type") == "Kauf" else "SELL"
        portfolio_security_index = security_indices[isin]
        account_security_index = portfolio_security_index
        transaction, transaction_uuid = build_transaction(
            row,
            templates[kind],
            portfolio_security_index,
            account_security_index,
            updated_at,
        )
        insert_chronologically(portfolio_transactions_node, "portfolio-transaction", transaction)
        if kind == "BUY":
            deposit = build_deposit(row, transaction_uuid, deposit_template, updated_at)
            insert_chronologically(account_transactions_node, "account-transaction", deposit)

    repaired_account_transactions = append_missing_account_transaction_references(
        account_transactions_node,
        portfolio_transactions_node,
    )

    after_fingerprint = sorted(
        (transaction.findtext("uuid") or "", transaction.findtext("type") or "", transaction.findtext("date") or "", transaction.findtext("amount") or "", transaction.findtext("shares") or "")
        for transaction in portfolio_transactions_node.findall("portfolio-transaction")
        if transaction.findtext("uuid") in {item[0] for item in original_fingerprint}
    )
    if original_fingerprint != after_fingerprint:
        raise ValueError("Bestehende Portfolio-Transaktionen wurden unerwartet verändert.")

    final_keys = build_existing_keys(portfolio_transactions_node.findall("portfolio-transaction"), securities)
    for row in missing:
        kind = "BUY" if row.get("transaction_type") == "Kauf" else "SELL"
        key = transaction_key(kind, row.get("execution_date", ""), row.get("isin", ""), row.get("quantity", "0"), cents(row.get("settlement_amount")))
        if key not in final_keys:
            raise ValueError(f"Neue Buchung fehlt nach Materialisierung: {key}")

    remaining_unlinked = count_unlinked_account_transactions(
        account_transactions_node,
        portfolio_transactions_node,
    )
    if remaining_unlinked:
        raise ValueError(
            f"Verifikation fehlgeschlagen: {remaining_unlinked} Kauf-/Verkaufsbuchungen "
            "fehlen weiterhin in der Referenzkonto-Transaktionsliste."
        )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = args.xml.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    backup = backup_dir / f"{args.xml.stem}__before-new-trades-{stamp}.xml.bak"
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
    verification_root = verification.getroot()
    verification_portfolio = next(node for node in verification_root.findall(".//portfolio") if node.findtext("uuid") == PORTFOLIO_UUID)
    verification_transactions = verification_portfolio.find("transactions").findall("portfolio-transaction")
    final_fingerprint = sorted(
        (transaction.findtext("uuid") or "", transaction.findtext("type") or "", transaction.findtext("date") or "", transaction.findtext("amount") or "", transaction.findtext("shares") or "")
        for transaction in verification_transactions
    )
    if len(final_fingerprint) != len(original_fingerprint) + len(missing):
        raise ValueError("Verifikation fehlgeschlagen: falsche Transaktionsanzahl.")
    print(f"XML: {args.xml}")
    print(f"Backup: {backup}")
    print(f"Hinzugefügt: BUY {counts['BUY']}, SELL {counts['SELL']}")
    print(f"Referenzkonto-Verknüpfungen ergänzt: {repaired_account_transactions}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
