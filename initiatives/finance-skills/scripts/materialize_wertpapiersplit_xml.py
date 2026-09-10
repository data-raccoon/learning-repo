"""Materialize verified Smartbroker split events into Portfolio Performance XML.

The script is deliberately dry-run by default. It reads the semicolon-separated
split extract, normalizes the broker ratio from old:new to Portfolio
Performance's new:old representation, rejects ambiguous securities or history,
creates a backup on apply, and verifies the resulting XML.

Historical share and quote normalization is opt-in via --adjust-history. The
script only applies it when the pre-split portfolio position matches the old
quantity reported by the broker and the quote boundary can be classified
unambiguously. Use --event-only only when historical normalization is already
handled separately or no historical position exists.
"""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_XML = Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml")
DEFAULT_SPLIT_CSV = PROJECT_ROOT / "data" / "extracts" / "smartbroker-wertpapiersplit.csv"
SHARES_SCALE = Decimal("100000000")
REQUIRED_FIELDS = {
    "event_type",
    "event_date",
    "isin",
    "old_quantity",
    "new_quantity",
    "ratio_from",
    "ratio_to",
}


@dataclass(frozen=True)
class SplitSpec:
    event_date: str
    isin: str
    old_quantity: Decimal
    new_quantity: Decimal
    ratio_from: Decimal
    ratio_to: Decimal
    security_name: str
    source_file: str

    @property
    def factor(self) -> Decimal:
        return self.ratio_to / self.ratio_from

    @property
    def pp_ratio(self) -> str:
        return f"{decimal_text(self.ratio_to)}:{decimal_text(self.ratio_from)}"


def decimal_value(value: str, field: str) -> Decimal:
    try:
        normalized = value.strip().replace(".", "").replace(",", ".")
        if "." in value and "," not in value:
            normalized = value.strip()
        result = Decimal(normalized)
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"Ungültige Zahl in {field}: {value!r}") from exc
    if result <= 0:
        raise ValueError(f"Zahl muss positiv sein in {field}: {value!r}")
    return result


def decimal_text(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def close_enough(left: Decimal, right: Decimal, tolerance: Decimal = Decimal("0.00000001")) -> bool:
    return abs(left - right) <= tolerance


def parse_date(value: str, field: str = "event_date") -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"Ungültiges Datum in {field}: {value!r}") from exc


def read_specs(path: Path, duplicate_window_days: int) -> tuple[list[SplitSpec], int]:
    if not path.is_file():
        raise ValueError(f"Split-CSV nicht gefunden: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        fields = set(reader.fieldnames or [])
        missing = REQUIRED_FIELDS - fields
        if missing:
            raise ValueError(f"Pflichtspalten fehlen: {', '.join(sorted(missing))}")

        specs: list[SplitSpec] = []
        for row_number, row in enumerate(reader, start=2):
            if row.get("event_type", "").strip().lower() != "split":
                continue
            try:
                event_date = row["event_date"].strip()
                parse_date(event_date)
                ratio_from = decimal_value(row["ratio_from"], "ratio_from")
                ratio_to = decimal_value(row["ratio_to"], "ratio_to")
                old_quantity = decimal_value(row["old_quantity"], "old_quantity")
                new_quantity = decimal_value(row["new_quantity"], "new_quantity")
                expected = old_quantity * ratio_to / ratio_from
                if not close_enough(expected, new_quantity):
                    raise ValueError(
                        f"old_quantity × ratio ergibt {expected}, nicht {new_quantity}"
                    )
                isin = row["isin"].strip().upper()
                if not isin:
                    raise ValueError("ISIN fehlt")
                specs.append(
                    SplitSpec(
                        event_date=event_date,
                        isin=isin,
                        old_quantity=old_quantity,
                        new_quantity=new_quantity,
                        ratio_from=ratio_from,
                        ratio_to=ratio_to,
                        security_name=row.get("security_name", "").strip(),
                        source_file=row.get("source_file", "").strip(),
                    )
                )
            except (KeyError, ValueError) as exc:
                raise ValueError(f"Zeile {row_number}: {exc}") from exc

    specs.sort(key=lambda item: (item.isin, item.event_date, item.pp_ratio))
    unique: list[SplitSpec] = []
    duplicates = 0
    for spec in specs:
        duplicate = False
        for previous in reversed(unique):
            if previous.isin != spec.isin or previous.pp_ratio != spec.pp_ratio:
                continue
            days = abs((parse_date(spec.event_date) - parse_date(previous.event_date)).days)
            if days <= duplicate_window_days:
                duplicates += 1
                duplicate = True
                break
            break
        if not duplicate:
            unique.append(spec)
    return unique, duplicates


def security_matches(text: str, isin: str) -> list[re.Match[str]]:
    return [
        match
        for match in re.finditer(r"<security>.*?</security>", text, re.DOTALL)
        if re.search(rf"<isin>{re.escape(isin)}</isin>", match.group(0))
    ]


def security_index(text: str, isin: str) -> int:
    matches = []
    for index, match in enumerate(re.finditer(r"<security>.*?</security>", text, re.DOTALL), start=1):
        if re.search(rf"<isin>{re.escape(isin)}</isin>", match.group(0)):
            matches.append(index)
    if len(matches) != 1:
        raise ValueError(f"ISIN nicht eindeutig in XML: {isin} ({len(matches)} Treffer)")
    return matches[0]


def existing_event_count(security: str, spec: SplitSpec) -> int:
    pattern = (
        rf"<event>\s*<date>{re.escape(spec.event_date)}</date>\s*"
        rf"<type>STOCK_SPLIT</type>\s*<details>{re.escape(spec.pp_ratio)}</details>\s*</event>"
    )
    return len(re.findall(pattern, security, re.DOTALL))


def has_conflicting_event(security: str, spec: SplitSpec) -> bool:
    pattern = (
        rf"<event>\s*<date>{re.escape(spec.event_date)}</date>\s*"
        rf"<type>STOCK_SPLIT</type>\s*<details>([^<]+)</details>\s*</event>"
    )
    return any(details != spec.pp_ratio for details in re.findall(pattern, security, re.DOTALL))


def event_text(spec: SplitSpec, event_indent: str) -> str:
    field_indent = event_indent + "  "
    return (
        f"{event_indent}<event>\n"
        f"{field_indent}<date>{spec.event_date}</date>\n"
        f"{field_indent}<type>STOCK_SPLIT</type>\n"
        f"{field_indent}<details>{spec.pp_ratio}</details>\n"
        f"{event_indent}</event>"
    )


def insert_event(security: str, spec: SplitSpec) -> tuple[str, bool]:
    if has_conflicting_event(security, spec):
        raise ValueError(f"Abweichendes STOCK_SPLIT-Event am selben Datum: {spec.isin} {spec.event_date}")
    count = existing_event_count(security, spec)
    if count > 1:
        raise ValueError(f"Split-Event mehrfach vorhanden: {spec.isin} {spec.event_date} {spec.pp_ratio}")
    if count == 1:
        return security, False

    events_match = re.search(r"<events(?:\s[^>]*)?>(?P<body>.*?)</events>", security, re.DOTALL)
    if events_match:
        body = events_match.group("body")
        existing_indent = re.search(r"\n([ \t]*)<event>", body)
        close_indent = re.search(r"\n([ \t]*)$", body)
        event_indent = existing_indent.group(1) if existing_indent else (close_indent.group(1) + "  " if close_indent else "        ")
        closing_indent = close_indent.group(1) if close_indent else "      "
        new_body = body.rstrip() + "\n" + event_text(spec, event_indent) + "\n" + closing_indent
        return security[:events_match.start("body")] + new_body + security[events_match.end("body") :], True

    empty_events = re.search(r"<events\s*/>", security)
    if empty_events:
        line_indent_match = re.search(r"\n([ \t]*)<events", security[: empty_events.start() + 1])
        events_indent = line_indent_match.group(1) if line_indent_match else "      "
        event_indent = events_indent + "  "
        replacement = (
            f"<events>\n{event_text(spec, event_indent)}\n{events_indent}</events>"
        )
        return security[: empty_events.start()] + replacement + security[empty_events.end() :], True

    close_match = re.search(r"\n([ \t]*)</security>\s*$", security)
    if not close_match:
        raise ValueError(f"Security-Block ohne einfügbaren events-Block: {spec.isin}")
    events_indent = close_match.group(1) + "  "
    replacement = (
        f"\n{events_indent}<events>\n"
        f"{event_text(spec, events_indent + '  ')}\n"
        f"{events_indent}</events>"
    )
    return security[: close_match.start()] + replacement + security[close_match.start() :], True


def transaction_matches(text: str, security_number: int, before: date) -> list[re.Match[str]]:
    matches: list[re.Match[str]] = []
    for match in re.finditer(r"<portfolio-transaction>.*?</portfolio-transaction>", text, re.DOTALL):
        block = match.group(0)
        if not re.search(rf"securities/security\[{security_number}\]", block):
            continue
        date_match = re.search(r"<date>(\d{4}-\d{2}-\d{2})T", block)
        type_match = re.search(r"<type>([^<]+)</type>", block)
        if not date_match or not type_match or parse_date(date_match.group(1)) >= before:
            continue
        if type_match.group(1) not in {"BUY", "SELL"}:
            raise ValueError(
                f"Nicht unterstützter historischer Transaktionstyp für security[{security_number}]: "
                f"{type_match.group(1)}"
            )
        if not re.search(r"<shares>\d+</shares>", block):
            raise ValueError(f"Historische Transaktion ohne eindeutige shares: {date_match.group(1)}")
        matches.append(match)
    return matches


def adjust_transaction_shares(text: str, spec: SplitSpec, security_number: int) -> tuple[str, int]:
    matches = transaction_matches(text, security_number, parse_date(spec.event_date))
    if not matches:
        if not close_enough(spec.old_quantity, Decimal("0")):
            raise ValueError(f"Keine historischen BUY/SELL-Transaktionen gefunden: {spec.isin}")
        return text, 0

    net = Decimal("0")
    updates: list[tuple[int, int, str, str]] = []
    for match in matches:
        block = match.group(0)
        transaction_type = re.search(r"<type>([^<]+)</type>", block).group(1)
        shares_match = re.search(r"<shares>(\d+)</shares>", block)
        raw = shares_match.group(1)
        units = Decimal(raw) / SHARES_SCALE
        net += units if transaction_type == "BUY" else -units
        updated = Decimal(raw) * spec.factor
        if updated != updated.to_integral_value():
            raise ValueError(f"Stückzahl nicht ganzzahlig skalierbar: {spec.isin} {raw} × {spec.factor}")
        updates.append((match.start(), match.end(), block, block.replace(f"<shares>{raw}</shares>", f"<shares>{int(updated)}</shares>", 1)))

    if close_enough(net, spec.new_quantity):
        raise ValueError(
            f"Historische Stückzahlen wirken bereits split-adjustiert: {spec.isin} "
            f"Bestand {net}, erwartete Vor-Split-Menge {spec.old_quantity}"
        )
    if not close_enough(net, spec.old_quantity):
        raise ValueError(
            f"Historischer Bestand passt nicht zur PDF: {spec.isin} "
            f"XML {net}, PDF vor Split {spec.old_quantity}"
        )

    updated_text = text
    for start, end, old_block, new_block in reversed(updates):
        updated_text = updated_text[:start] + new_block + updated_text[end:]
    return updated_text, len(updates)


def quote_cutovers(values: list[str], specs: list[SplitSpec]) -> dict[str, date]:
    result = {spec.isin: parse_date(spec.event_date) for spec in specs}
    for value in values:
        if "=" not in value:
            raise ValueError(f"--quote-cutover erwartet ISIN=YYYY-MM-DD: {value}")
        isin, raw_date = value.split("=", 1)
        result[isin.strip().upper()] = parse_date(raw_date.strip(), "quote_cutover")
    return result


def adjust_quotes(security: str, spec: SplitSpec, cutover: date) -> tuple[str, int, str]:
    prices_match = re.search(r"<prices>(?P<body>.*?)</prices>", security, re.DOTALL)
    if not prices_match:
        raise ValueError(f"Keine Kursreihe gefunden: {spec.isin}")
    price_pattern = re.compile(r'<price\s+t="(\d{4}-\d{2}-\d{2})"\s+v="(\d+)"\s*/>')
    prices = [(match, parse_date(match.group(1)), int(match.group(2))) for match in price_pattern.finditer(prices_match.group("body"))]
    before = [item for item in prices if item[1] < cutover]
    after = [item for item in prices if item[1] >= cutover]
    if not before or not after:
        raise ValueError(f"Kursgrenze nicht gefunden: {spec.isin} {cutover}")
    boundary_ratio = Decimal(before[-1][2]) / Decimal(after[0][2])
    if abs(boundary_ratio - spec.factor) <= max(spec.factor * Decimal("0.20"), Decimal("0.20")):
        state = "old_scale"
    elif abs(boundary_ratio - Decimal("1")) <= Decimal("0.20"):
        state = "already_adjusted"
    else:
        raise ValueError(f"Unklare Kurs-Skalierung an der Split-Grenze: {spec.isin} {boundary_ratio}")
    if state == "already_adjusted":
        return security, 0, state

    changes = 0
    body = prices_match.group("body")

    def replace_price(match: re.Match[str]) -> str:
        nonlocal changes
        price_date = parse_date(match.group(1))
        if price_date >= cutover:
            return match.group(0)
        value = Decimal(match.group(2)) / spec.factor
        if value != value.to_integral_value():
            raise ValueError(f"Kurs nicht verlustfrei teilbar: {spec.isin} {match.group(1)}")
        changes += 1
        return f'<price t="{match.group(1)}" v="{int(value)}" />'

    new_body = price_pattern.sub(replace_price, body)
    return security[: prices_match.start("body")] + new_body + security[prices_match.end("body") :], changes, state


def apply_specs(original: str, specs: list[SplitSpec], adjust_history: bool, cutovers: dict[str, date]) -> tuple[str, list[dict[str, object]]]:
    text = original
    results: list[dict[str, object]] = []
    for spec in specs:
        matches = security_matches(text, spec.isin)
        if len(matches) != 1:
            raise ValueError(f"ISIN nicht eindeutig in XML: {spec.isin} ({len(matches)} Treffer)")
        security = matches[0].group(0)
        if existing_event_count(security, spec) == 1:
            results.append({"spec": spec, "status": "exists", "transactions": 0, "quotes": 0})
            continue
        updated_security, added = insert_event(security, spec)
        if not added:
            raise ValueError(f"Split konnte nicht als neu klassifiziert werden: {spec.isin}")
        transactions = 0
        quotes = 0
        quote_state = "not_requested"
        if adjust_history:
            number = security_index(text, spec.isin)
            text, transactions = adjust_transaction_shares(text, spec, number)
            matches = security_matches(text, spec.isin)
            updated_security = matches[0].group(0)
            updated_security, quotes, quote_state = adjust_quotes(updated_security, spec, cutovers[spec.isin])
        start, end = matches[0].start(), matches[0].end()
        text = text[:start] + updated_security + text[end:]
        results.append({"spec": spec, "status": "new", "transactions": transactions, "quotes": quotes, "quote_state": quote_state})
    return text, results


def verify(path: Path, specs: list[SplitSpec]) -> None:
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    security_nodes = list(root.findall("./securities/security"))
    for spec in specs:
        nodes = [node for node in security_nodes if node.findtext("isin", "").strip().upper() == spec.isin]
        if len(nodes) != 1:
            raise ValueError(f"Verifikation: ISIN nicht eindeutig: {spec.isin}")
        events = [
            event
            for event in nodes[0].findall("./events/event")
            if event.findtext("type", "") == "STOCK_SPLIT"
            and event.findtext("date", "") == spec.event_date
            and event.findtext("details", "") == spec.pp_ratio
        ]
        if len(events) != 1:
            raise ValueError(f"Verifikation: Split-Event nicht genau einmal vorhanden: {spec.isin}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Materialisiert verifizierte Smartbroker-Splits in Portfolio-AI.xml.")
    parser.add_argument("--xml", type=Path, default=DEFAULT_XML)
    parser.add_argument("--split-csv", type=Path, default=DEFAULT_SPLIT_CSV)
    parser.add_argument("--apply", action="store_true", help="Sicherung erstellen und XML ersetzen.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--adjust-history", action="store_true", help="Historische Stückzahlen und Kurse sicher normalisieren.")
    mode.add_argument("--event-only", action="store_true", help="Nur das STOCK_SPLIT-Event schreiben.")
    parser.add_argument("--quote-cutover", action="append", default=[], metavar="ISIN=YYYY-MM-DD")
    parser.add_argument("--duplicate-window-days", type=int, default=14)
    args = parser.parse_args()

    if not args.xml.is_file():
        raise SystemExit(f"XML nicht gefunden: {args.xml}")
    if args.duplicate_window_days < 0:
        raise SystemExit("--duplicate-window-days darf nicht negativ sein.")
    if args.apply and not (args.adjust_history or args.event_only):
        raise SystemExit("--apply benötigt entweder --adjust-history oder --event-only.")

    try:
        specs, duplicates = read_specs(args.split_csv, args.duplicate_window_days)
        cutovers = quote_cutovers(args.quote_cutover, specs)
        original = args.xml.read_text(encoding="utf-8")
        updated, results = apply_specs(original, specs, args.adjust_history, cutovers)
        changed = [result for result in results if result["status"] == "new"]
        print(f"CSV: {args.split_csv}")
        print(f"Geprüfte eindeutige Split-Ereignisse: {len(specs)}")
        print(f"Als Dokumentduplikat zusammengeführt: {duplicates}")
        print(f"Bereits in XML vorhanden: {len(specs) - len(changed)}")
        print(f"Neu zu materialisieren: {len(changed)}")
        for result in changed:
            spec = result["spec"]
            print(
                f"  {spec.isin} {spec.event_date} {spec.pp_ratio}: "
                f"Transaktionen={result['transactions']}, Kurse={result['quotes']}"
            )
        if not changed:
            return 0
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".xml", delete=False) as handle:
            temp_path = Path(handle.name)
            handle.write(updated)
        try:
            verify(temp_path, specs)
        finally:
            temp_path.unlink(missing_ok=True)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    if not args.apply:
        mode_name = "adjust-history" if args.adjust_history else "event-only/plan"
        print(f"DRY-RUN ({mode_name}): XML nicht geändert.")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = args.xml.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    backup = backup_dir / f"{args.xml.stem}__before-generic-split-{stamp}.xml.bak"
    if backup.exists():
        raise SystemExit(f"Sicherung existiert bereits: {backup}")
    shutil.copy2(args.xml, backup)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".tmp", dir=args.xml.parent, delete=False) as handle:
        output_path = Path(handle.name)
        handle.write(updated)
    try:
        output_path.replace(args.xml)
    finally:
        output_path.unlink(missing_ok=True)
    verify(args.xml, specs)
    print(f"XML geschrieben: {args.xml}")
    print(f"Backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
