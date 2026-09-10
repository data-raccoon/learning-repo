---
name: smartbroker-portfolio-split-extract
description: Extract Smartbroker+/Baader Bank stock-split booking notices from depot PDFs into a Portfolio Performance companion CSV.
---

# Smartbroker Portfolio Split Extract

Use this skill when the user wants to extract stock splits from Smartbroker+/Baader Bank depot PDFs.

## Scope and defaults

- Source PDFs: `C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot`
- Portfolio reference: `C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml`
- Output: `initiatives\finance-skills\data\extracts\smartbroker-wertpapiersplit.csv`
- Processing state: `initiatives\finance-skills\data\state\smartbroker-wertpapiersplit.processed.csv`
- Candidate documents are PDF files named with `wertpapier-ereignis` plus PDFs in `Kapitalmaßnahmen`.
- Included documents must contain a `Buchungsanzeige Split` with matching Ausbuchung and Einbuchung sections.
- Other capital measures, offers, tax documents, statements, and contracts are ignored.

The output is a UTF-8 CSV with semicolon separators and dot-decimal numbers. It contains the effective event date, ISIN/WKN, security name, old and new quantity, broker split ratio, multiplier, optional FX conversion, depot and document references, source PDF, and a conservative `likely_existing_in_portfolio` flag. The broker ratio is old:new (for example `1:25`); Portfolio Performance stores the corresponding multiplier-first ratio as `25:1`. The flag is `JA` only for an exact ISIN, date, and normalized ratio match against `STOCK_SPLIT` events in the XML. The companion state CSV records each candidate PDF's relative path, SHA-256, status, and timestamps. The XML is not modified.

## Procedure

1. Confirm the source root, XML reference, and output path. Override them with the script options when the user's files are elsewhere.
2. Ensure the dependency in `requirements.txt` is available. Use the repository-approved Python interpreter.
3. Run `scripts\extract_wertpapiersplit.py` from the repository root. Use `--dry-run` first when paths or the source set changed materially. Use `--state` to override the state CSV path.
4. Inspect the reported counts and generated CSV. The extractor aborts if the Ausbuchung, Einbuchung, ratio, or quantity consistency check fails.
5. Do not modify `Portfolio-AI.xml`. Import or merge decisions require a separate explicit user request.

Example:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_wertpapiersplit.py
```

For a preview without writing the CSV:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_wertpapiersplit.py --dry-run
```
