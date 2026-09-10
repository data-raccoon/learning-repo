"""Repair missing Forex data on transaction units in a Portfolio XML."""

from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path
import re
import xml.etree.ElementTree as ET


UNIT_RE = re.compile(
    r'<unit type="(GROSS_VALUE|TAX)">'
    r'\s*<amount currency="([A-Z]+)" amount="([0-9]+)" />\s*</unit>'
)


def repair(text: str) -> tuple[str, int]:
    changes = 0
    output: list[str] = []
    cursor = 0
    for match in re.finditer(r"<portfolio-transaction>", text):
        output.append(text[cursor:match.start()])
        end = text.find("</portfolio-transaction>", match.end())
        if end < 0:
            raise ValueError("Ein portfolio-transaction-Block ist unvollständig.")
        end += len("</portfolio-transaction>")
        block = text[match.start():end]

        def add_forex(unit_match: re.Match[str]) -> str:
            nonlocal changes
            unit_type, currency, amount = unit_match.groups()
            changes += 1
            return (
                f'<unit type="{unit_type}"><amount currency="{currency}" amount="{amount}" />'
                f'<forex currency="{currency}" amount="{amount}" />'
                '<exchangeRate>1.0000000000</exchangeRate></unit>'
            )

        block = UNIT_RE.sub(add_forex, block)
        output.append(block)
        cursor = end
    output.append(text[cursor:])
    return "".join(output), changes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    repaired, changes = repair(original)
    ET.fromstring(repaired)
    print(f"Transaktionseinheiten mit Forex ergänzt: {changes}")
    if not args.apply or changes == 0:
        print("DRY-RUN: keine Datei geändert." if not args.apply else "Bereits repariert.")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = args.path.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    backup = backup_dir / f"{args.path.stem}__before-transaction-unit-fix-{stamp}.xml.bak"
    shutil.copy2(args.path, backup)
    args.path.write_text(repaired, encoding="utf-8", newline="")
    print(f"Backup: {backup}")
    print(f"XML geschrieben: {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
