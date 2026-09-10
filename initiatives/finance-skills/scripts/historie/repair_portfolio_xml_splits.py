"""Repair split valuation in a Portfolio Performance XML.

The XML uses Portfolio Performance's normal split representation: historical
portfolio transaction quantities are converted, and pre-split quotes are
converted only where the feed is still in the old price scale. The script is
dry-run by default and preserves the original XML serialization.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET


DEFAULT_XML = Path(r"C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPLIT_CONFIG = PROJECT_ROOT / "data" / "private" / "repair_portfolio_xml_splits.json"


def load_splits(path: Path) -> dict[str, dict[str, str | int]]:
    """Load the private, ignored split-repair specifications."""
    try:
        with path.open(encoding="utf-8") as handle:
            splits = json.load(handle)
    except FileNotFoundError as exc:
        raise SystemExit(f"Private split configuration not found: {path}") from exc
    if not isinstance(splits, dict) or not splits:
        raise SystemExit(f"Private split configuration is empty or invalid: {path}")
    return splits


def security_block(text: str, isin: str) -> tuple[int, int, str]:
    for match in re.finditer(r"<security>.*?</security>", text, re.DOTALL):
        if f"<isin>{isin}</isin>" in match.group(0):
            return match.start(), match.end(), match.group(0)
    raise ValueError(f"Security mit ISIN nicht gefunden: {isin}")


def transaction_block(text: str, security_suffix: str, date: str) -> tuple[int, int, str]:
    candidates = []
    for match in re.finditer(r"<portfolio-transaction>.*?</portfolio-transaction>", text, re.DOTALL):
        block = match.group(0)
        if (
            f"<date>{date}T" in block
            and security_suffix in block
            and "<type>BUY</type>" in block
        ):
            candidates.append((match.start(), match.end(), block))
    if len(candidates) != 1:
        raise ValueError(f"BUY-Transaktion nicht eindeutig gefunden: {security_suffix} {date}")
    return candidates[0]


def repair_text(text: str, splits: dict[str, dict[str, str | int]]) -> tuple[str, dict[str, int]]:
    counts = {"transactions": 0, "booking_quotes": 0, "event_dates": 0}

    for isin, spec in splits.items():
        start, end, block = transaction_block(text, spec["security_suffix"], spec["transaction_date"])
        old_shares = spec["old_shares"]
        new_shares = spec["new_shares"]
        if block.count(f"<shares>{old_shares}</shares>") == 1:
            block = block.replace(
                f"<shares>{old_shares}</shares>",
                f"<shares>{new_shares}</shares>",
                1,
            )
            text = text[:start] + block + text[end:]
            counts["transactions"] += 1
        elif block.count(f"<shares>{new_shares}</shares>") != 1:
            raise ValueError(f"Unerwartete Stueckzahl in {isin}")

        security_start, security_end, security = security_block(text, isin)
        if spec["old_event_date"] != spec["event_date"]:
            event_pattern = (
                rf"(<event>\s*<date>){re.escape(spec['old_event_date'])}"
                rf"(</date>\s*<type>STOCK_SPLIT</type>\s*<details>{re.escape(spec['ratio'])}</details>\s*</event>)"
            )
            security, changed = re.subn(
                event_pattern,
                rf"\g<1>{spec['event_date']}\g<2>",
                security,
                count=1,
                flags=re.DOTALL,
            )
            if changed == 1:
                counts["event_dates"] += 1
            elif not re.search(
                rf"<date>{re.escape(spec['event_date'])}</date>\s*"
                rf"<type>STOCK_SPLIT</type>\s*"
                rf"<details>{re.escape(spec['ratio'])}</details>",
                security,
                re.DOTALL,
            ):
                raise ValueError(f"Split-Event nicht eindeutig gefunden: {isin}")

        if spec["quote_cutover"]:
            prices = [
                (match.group(1), int(match.group(2)))
                for match in re.finditer(
                    r'<price t="([0-9-]+)" v="([0-9]+)" />',
                    security,
                )
            ]
            before = [value for date, value in prices if date < spec["quote_cutover"]]
            at_cutover = [value for date, value in prices if date == spec["quote_cutover"]]
            if not before or not at_cutover:
                raise ValueError(f"Kursgrenze nicht gefunden: {isin}")
            boundary_ratio = before[-1] / at_cutover[0]
            if abs(boundary_ratio - spec["factor"]) < spec["factor"] * 0.2:
                quotes_already_adjusted = False
            elif abs(boundary_ratio - 1) < 0.2:
                quotes_already_adjusted = True
            else:
                raise ValueError(f"Unklare Kurs-Skalierung an der Split-Grenze: {isin}")

            def convert_quote(match: re.Match[str]) -> str:
                date, value_text = match.group(1), match.group(2)
                if quotes_already_adjusted or date >= spec["quote_cutover"]:
                    return match.group(0)
                value = int(value_text)
                if value % spec["factor"] != 0:
                    raise ValueError(f"Kurs nicht verlustfrei teilbar: {isin} {date} {value}")
                counts["booking_quotes"] += 1
                return f'<price t="{date}" v="{value // spec["factor"]}" />'

            security = re.sub(
                r'<price t="([0-9-]+)" v="([0-9]+)" />',
                convert_quote,
                security,
            )
        text = text[:security_start] + security + text[security_end:]

    return text, counts


def verify(path: Path, splits: dict[str, dict[str, str | int]]) -> None:
    root = ET.parse(path).getroot()
    securities = {
        node.findtext("isin", ""): node
        for node in root.findall("./securities/security")
    }
    for isin, spec in splits.items():
        security = securities.get(isin)
        if security is None:
            raise ValueError(f"Verifikation: Security fehlt: {isin}")
        matching_events = [
            event
            for event in security.findall("./events/event")
            if event.findtext("type") == "STOCK_SPLIT"
            and event.findtext("date") == spec["event_date"]
            and event.findtext("details") == spec["ratio"]
        ]
        if len(matching_events) != 1:
            raise ValueError(f"Verifikation: Split-Event falsch: {isin}")
    text = path.read_text(encoding="utf-8")
    for isin, spec in splits.items():
        _, _, block = transaction_block(text, spec["security_suffix"], spec["transaction_date"])
        if f"<shares>{spec['new_shares']}</shares>" not in block:
            raise ValueError(f"Verifikation: Stückzahl falsch: {isin}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Repariert PP-Splits für korrekte Bewertungen.")
    parser.add_argument("--xml", type=Path, default=DEFAULT_XML)
    parser.add_argument("--config", type=Path, default=DEFAULT_SPLIT_CONFIG, help="Private, ignored split configuration.")
    parser.add_argument("--apply", action="store_true", help="Sicherung erstellen und XML ersetzen.")
    args = parser.parse_args()
    splits = load_splits(args.config)
    if not args.xml.is_file():
        raise SystemExit(f"XML nicht gefunden: {args.xml}")

    original = args.xml.read_text(encoding="utf-8")
    repaired, counts = repair_text(original, splits)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".xml", delete=False) as handle:
        temp_path = Path(handle.name)
        handle.write(repaired)
    try:
        verify(temp_path, splits)
    finally:
        temp_path.unlink(missing_ok=True)

    action = "DRY-RUN" if not args.apply else "APPLY"
    print(
        f"{action}: Transaktionen angepasst={counts['transactions']}, "
        f"Booking-Kurse angepasst={counts['booking_quotes']}, "
        f"Eventdaten angepasst={counts['event_dates']}"
    )
    if not args.apply:
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = args.xml.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    backup = backup_dir / f"{args.xml.stem}__before-split-pp-fix-{stamp}.xml.bak"
    if backup.exists():
        raise SystemExit(f"Sicherung existiert bereits: {backup}")
    shutil.copy2(args.xml, backup)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".tmp",
        dir=args.xml.parent,
        delete=False,
    ) as handle:
        output_path = Path(handle.name)
        handle.write(repaired)
    try:
        output_path.replace(args.xml)
    finally:
        output_path.unlink(missing_ok=True)
    verify(args.xml, splits)
    print(f"XML geschrieben: {args.xml}")
    print(f"Backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
