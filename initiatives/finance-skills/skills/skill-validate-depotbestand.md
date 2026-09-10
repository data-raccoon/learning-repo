---
name: smartbroker-depotbestand-validation
description: Compare reconstructed Portfolio Performance XML holdings at each quarterly or annual statement date with the Smartbroker depot holdings CSV.
---

# Smartbroker Depotbestand Validation

Use this skill after the unified `extract_all.py` batch extraction when the user wants to validate the reconstructed Portfolio Performance holdings against bank snapshots.

## Scope and defaults

- Statements: `initiatives\finance-skills\data\extracts\smartbroker-depotaufstellung.csv`
- Portfolio reference: `C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml`
- Output: `initiatives\finance-skills\data\reports\smartbroker-depotaufstellung.validation.csv`

The validator reconstructs quantities from dated `BUY`, `SELL`, `DELIVERY_INBOUND`, and `DELIVERY_OUTBOUND` portfolio transactions and compares aggregated quantities by security at each PDF as-of date. XML stock-split events are calibrated against the latest PDF snapshot before and the first snapshot after the event: only events not already reflected in transaction quantities are applied, in the direction supported by both snapshots. This prevents double-adjustment while recognizing newly added split events. Duplicate PDF positions at different custody locations are aggregated only for comparison. The source CSV remains unchanged, and the XML is read-only.

An exact ISIN match is preferred. When an instrument's ISIN changed historically, a unique security-name match is recorded as `security_name` in `match_method` so that the result remains auditable.

## Procedure

1. Ensure `smartbroker-depotaufstellung.csv` is current. Refresh it with `extract_all.py --only depotaufstellung` if new bank PDFs were added or changed.
2. Confirm that the XML path points to the intended Portfolio Performance file. The validator reads it only; it never writes to it.
3. Run the validator once with `--dry-run` and inspect the count of `OK` and non-`OK` rows.
4. Run it without `--dry-run` to save the complete comparison report. Use `--tolerance` only when fractional-share rounding makes a small difference legitimate.
5. Review `ABWEICHUNG`, `NUR_IN_PDF`, and `NUR_IN_XML` rows. A `security_name` match indicates a historical ISIN change and should remain visible in the audit trail.

The comparison report contains the PDF quantity, XML quantity, signed delta, PDF market value, PDF depot value, matching method, and status. It compares quantities, not valuation, because historical PDF market values and Portfolio Performance quote data are separate concerns.

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\validate_depotbestand.py --dry-run
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\finance-skills\scripts\validate_depotbestand.py
```
