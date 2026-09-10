---
name: smartbroker-add-wertpapiersplits-to-portfolio
description: Add verified Smartbroker+/Baader Bank stock-split events to a Portfolio Performance XML and, when explicitly requested, convert affected historical portfolio transaction shares.
---

# Smartbroker Split Events to Portfolio XML

Use this skill when the user explicitly asks to transfer missing stock splits from the Smartbroker PDF extract into `Portfolio-AI.xml`.

## Inputs and boundaries

- Split extract: `initiatives\finance-skills\data\extracts\smartbroker-wertpapiersplit.csv`
- Portfolio XML: `C:\Users\stevr\OneDrive\Dokumente\Portfolio\Portfolio-AI.xml`
- The source of truth for the event is the PDF-derived CSV; the XML is only updated after checking the exact ISIN, effective date, and ratio.
- Add or correct only `<event>` entries with `<type>STOCK_SPLIT</type>` below the matching security's `<events>` element. Portfolio Performance uses multiplier-first ratios such as `5:1` and `25:1`; broker PDFs may state the same conversion as `1:5` and `1:25`.
- When a `STOCK_SPLIT` event is materialized, use Portfolio Performance's valuation-compatible representation: convert affected historical `portfolio-transaction` share counts by the split factor and normalize pre-split quotes only when the quote feed is still in the old price scale. Keep cash amounts, fees, taxes, and cash-account entries unchanged.

## Procedure

1. Read the split CSV and select rows that are not already present. Normalize the broker ratio from old:new to Portfolio Performance's multiplier-first form (`ratio_to:ratio_from`). Treat repeated broker documents for the same corporate action as one event when the ISIN and ratio agree; use the ex-date, meaning the first trading date on the split-adjusted price.
2. Resolve each CSV ISIN to exactly one `<security>` in the XML. Stop if a security is missing or ambiguous.
3. Run `scripts\materialize_wertpapiersplit_xml.py` without `--apply` and with `--adjust-history` for a complete dry-run. Use `--event-only` only when historical normalization is already handled separately or no historical position exists. If the quote series changes before the broker event date, pass one or more `--quote-cutover ISIN=YYYY-MM-DD` values.
4. Review the dry-run output. It must identify the exact ISIN, normalized ratio, duplicate rows, historical transactions, and quote changes. Stop if the pre-split XML position does not match the broker's `old_quantity`.
5. After explicit approval, rerun the same command with `--apply`. The script creates a unique backup, preserves the XML serialization, inserts the `STOCK_SPLIT` event, converts affected historical shares, and normalizes pre-split quotes only when their scale is unambiguous.
6. Run `extract_all.py --only wertpapiersplit --dry-run` again and require all corresponding rows to report `likely_existing_in_portfolio=JA`. Then run the depot validator and report the number of events, converted transactions, adjusted quotes, backup path, and skipped duplicates. Do not proceed with a separate CSV import into Portfolio Performance unless the user separately requests it.

## Safety stop conditions

Stop before writing if the CSV is missing, required split fields are incomplete, the old/new quantity relationship does not match the ratio, the XML is not parseable, an ISIN is not unique, a repeated document cannot be classified as a duplicate, a transaction share count cannot be mapped unambiguously, or the backup cannot be created. A normal extractor run or a `--dry-run` does not by itself authorize XML mutation; the user must explicitly request the update.

## Existing implementation

Use `initiatives\finance-skills\scripts\extract_all.py --only wertpapiersplit` to produce or refresh the PDF extract and to verify the resulting XML reference status. Use `initiatives\finance-skills\scripts\materialize_wertpapiersplit_xml.py` for the controlled XML update. The historical `scripts\historie\repair_portfolio_xml_splits.py` remains limited to the documented legacy corrections and is not the new-split entry point.
