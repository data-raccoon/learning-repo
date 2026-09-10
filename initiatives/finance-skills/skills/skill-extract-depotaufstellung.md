---
name: smartbroker-depotaufstellung-extract
description: Extract Smartbroker+/Baader Bank quarterly and annual depot holdings from PDF statements into a validation-friendly companion CSV.
---

# Smartbroker Depotaufstellung Extract

Use this skill when the user wants to extract the holdings shown in Smartbroker+/Baader Bank quarterly or annual depot statements.

## Scope and defaults

- Source PDFs: `C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot\Kontoauszüge Quartal & Jahr`
- Output: `initiatives\finance-skills\data\extracts\smartbroker-depotaufstellung.csv`
- Processing state: `initiatives\finance-skills\data\state\smartbroker-depotaufstellung.processed.csv`
- The script scans PDFs below the source root and includes documents containing `Depotauszug per ...` or `MIFID II per ...` plus a `Depotwert`.
- Other account statements, transaction documents, tax documents, and contracts are ignored.

The output is UTF-8 CSV with semicolon separators and dot-decimal numbers. It contains one row per reported holding and preserves duplicate ISINs when the bank reports them at different custody locations. Each row includes statement type, period, as-of date, ISIN/WKN, quantity, price, market value, category, custody information, blocked quantity details, total depot value, and source PDF.

## Procedure

1. Confirm the source root and output path. Override them with the script options when the user's files are elsewhere.
2. Ensure the dependency in `requirements.txt` is available. Use the repository-approved Python interpreter.
3. Run `extract_depotaufstellung.py` from the repository root. Use `--dry-run` first when paths or the source set changed materially.
4. Inspect the reported statement and position counts and review the generated CSV. Required validation fields are statement date, ISIN, quantity, market value, and total depot value.
5. Do not modify `Portfolio-AI.xml` or infer transactions from these snapshots. A later validation step can compare each snapshot with the reconstructed portfolio holdings.

Example:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_depotaufstellung.py --dry-run
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_depotaufstellung.py
```
