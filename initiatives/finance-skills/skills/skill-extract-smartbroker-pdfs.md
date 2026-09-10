---
name: extract-all-smartbroker-pdfs
description: Classify and extract a batch of Smartbroker/Baader PDFs into the existing finance CSV outputs.
---

# Extract All Smartbroker PDFs

Use the unified batch entry point when new PDFs are added. It scans the source
tree once, extracts PDF text once per file, classifies from document markers,
and dispatches to the flat parser adapters under
scripts/finance_extract/parser_*.py.

## Procedure

1. Place the new PDFs below the configured Smartbroker source root.
2. Run the dry-run from the repository root:

       & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_all.py --dry-run

3. Review the counts, unknown PDFs, and parser errors.
4. Resolve unknown or failed documents before writing outputs.
5. Run the same command without --dry-run.
6. Review the generated CSVs and the batch state file under data/state/.

The default mode skips PDFs whose content hash and previous status show that
they were already checked successfully. The modes are:

- --skip: incremental processing; this is the default;
- --force: reprocess all currently present PDFs while retaining rows for
  missing source files;
- --rebuild: explicitly regenerate all CSVs and the batch state from the
  current PDF tree. This is the only mode that removes stale generated rows.

Use --force after changing parser logic. Use --rebuild when the generated
outputs or state file need a clean regeneration.

The classifier uses PDF content markers:

- Wertpapierabrechnung: Kauf or Verkauf -> settlement output;
- Verkauf also -> taxable sales-gain output;
- Dividendenabrechnung -> dividend output;
- Vorabpauschale -> Vorabpauschale output;
- Buchungsanzeige Split -> securities-split output;
- Steuerbescheinigung -> annual tax-certificate output;
- Depotauszug per or MIFID II per -> depot statement output.

Unknown documents are reported and are not written to an extraction CSV.
The batch workflow never modifies the Portfolio-Performance XML. XML
materialization remains a separate, explicitly reviewed step.

Use --only for a targeted rerun, for example:

       & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\extract_all.py --only dividende vorabpauschale --dry-run
