---
name: smartbroker-portfolio-extract
description: Extract actual Smartbroker+/Baader Bank purchase and sale settlements from depot PDFs into a Portfolio Performance companion CSV, while flagging likely existing XML bookings.
---

# Smartbroker Portfolio Extract

Use this skill when the user wants to refresh transaction data for the Smartbroker+/Baader Bank depot used by Portfolio Performance.

## Scope and defaults

- Source PDFs: `C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot`
- Portfolio reference: `C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml`
- Output: `initiatives\finance-skills\data\extracts\smartbroker-wertpapierkauf.csv`
- Processing state: `initiatives\finance-skills\data\state\smartbroker-wertpapierkauf.processed.csv`
- The script only scans directories whose names end in `Abrechnungen`.
- It includes PDFs whose text contains `Wertpapierabrechnung: Kauf` or `Wertpapierabrechnung: Verkauf`.
- It excludes `Kosteninformation`, `Gesamtkostenübersicht`, event notices, tax documents, statements, and contracts.

The output is a UTF-8 CSV with semicolon separators. Amounts and prices use a dot as the decimal separator. It contains order, execution, and value dates; transaction type; ISIN/WKN and security name; quantity; price; course value; fees; settlement amount; account; source PDF; and a conservative `likely_existing_in_portfolio` flag. The flag is `JA` only for an exact ISIN, execution-date, and quantity match against `portfolio-transaction` entries in the XML; it is a review aid, not a definitive duplicate decision. The companion state CSV records each candidate PDF's relative path, SHA-256, status, and timestamps, making new, changed, unchanged, and missing documents visible.

## Procedure

1. Confirm the source root, XML reference, and output path. Override them with the script options when the user's files are elsewhere.
2. Ensure the dependency in `requirements.txt` is available. Use the repository-approved Python interpreter and install only this requirement if necessary.
3. Run `scripts\extract_wertpapierkauf.py` from the repository root. Use `--dry-run` first when paths or the source set changed materially. Use `--state` to override the state CSV path.
4. Inspect the reported counts and the generated CSV. Required fields (`isin`, `quantity`, `execution_date`, and `settlement_amount`) must be populated.
5. Do not modify `Portfolio-AI.xml` in this skill. Later import or merge decisions require a separate explicit user request.

Example:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_wertpapierkauf.py
```

For a preview without writing the CSV:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_wertpapierkauf.py --dry-run
```
