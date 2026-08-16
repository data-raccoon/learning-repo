# Source acquisition

## Resolution strategy
1. Identify legal entity, ticker, exchange, domicile, and fiscal year from the issuer IR site.
2. For US issuers, cross-check SEC EDGAR company facts and CIK; prefer the filed 10-K and latest 10-Q. For German issuers, use the issuer IR archive and Bundesanzeiger; for other domiciles use the regulated exchange/filing repository and issuer IR archive.
3. Resolve an earnings release and, when useful, an IR presentation separately from the statutory filing.

## Identity checklist
Read the cover/title page, not just a search result. Confirm entity name, reporting period/fiscal year, document type, and original-language filing. Reject presentations, summaries, and machine translations when the requested report is an original filing. Record notes and fail closed on ambiguity.

## Integrity and cache
Download bytes, compute SHA-256, record URL, retrieval timestamp, page count, and verification booleans in `sources.json`. Immutable filings have infinite TTL (`immutable: true`); estimates snapshots use a short TTL, normally 21 days. Reuse an immutable hash; refresh a stale estimate snapshot.

## Free-estimate tiers
- Tier 1: company guidance in an annual report or earnings release (`origin: guidance`).
- Tier 2: IR presentation or capital-markets-day mid-term targets (`origin: guidance`).
- Tier 3: freely accessible aggregator consensus mean (`origin: consensus`), fragile and optional.
Record tier, `source_id`, and `as_of` for each figure. Absence of tier-three consensus is normal.

Acquisition failures (wrong entity, period, document, or bytes) are upstream identity/integrity failures and halt the pipeline. Extraction failures are downstream misread-number failures and require extraction QA; they are not interchangeable.
