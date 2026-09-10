---
name: smartbroker-dividend-extract
description: Extract Smartbroker+/Baader Bank dividend settlements from depot PDFs into a tax-aware companion CSV.
---

# Smartbroker Dividend Extract

Use this skill when the user wants to refresh dividend and withholding-tax data from the Smartbroker+/Baader Bank depot.

## Scope and defaults

- Source PDFs: `C:\Users\stevr\OneDrive\2 - Area\Finance\Smartbroker+ - Depot`
- Output: `initiatives\finance-skills\data\extracts\smartbroker-dividende.csv`
- Processing state: `initiatives\finance-skills\data\state\smartbroker-dividende.processed.csv`
- The script scans PDF candidates in `Mitteilungen`, `Abrechnungen`, and files named `wertpapier-ereignis`.
- It extracts only documents whose text contains `Dividendenabrechnung`.
- It ignores `Vorabpauschale`, splits, other capital events, annual tax certificates, tax equalization notices, and account statements.

The output is a UTF-8 CSV with semicolon separators. Amounts and prices use a dot as the decimal separator. It includes ex-date, payment date, payment period, ISIN/WKN, security name, quantity, dividend rate, currency conversion, gross amount, German capital-gains tax, solidarity surcharge, church tax, foreign withholding tax, credited withholding tax change, reclaimable foreign tax, taxable amount, settlement amount, account, document references, and source PDF.

## Procedure

1. Confirm the source root and output path. Override them with the script options when the user's files are elsewhere.
2. Ensure the dependency in `requirements.txt` is available. Use the repository-approved Python interpreter.
3. Run `extract_dividende.py --dry-run` first when paths or document layouts changed materially.
4. Inspect the reported counts and the generated CSV. Required fields are `payment_date`, `isin`, `quantity`, `gross_amount_eur`, and `settlement_amount`.
5. Treat `reclaimable_foreign_tax` as a review field for a possible source-country refund. It is not a tax decision and does not replace the annual tax certificate or tax return.

Example:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_dividende.py
```

For a preview without writing the CSV:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_dividende.py --dry-run
```
