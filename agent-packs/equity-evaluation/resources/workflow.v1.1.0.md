# equity-research v1.1.0 workflow

0. **Acquire and verify (gate).** `source-acquirer` resolves IR/EDGAR/Bundesanzeiger identities, downloads ten annual reports plus latest interim, verifies cover pages, hashes files, and records `sources.json`. Run `verify_sources.py`. Halt on hash mismatch, wrong identity, stale non-immutable source, missing required year, or broken source reference.

1. **Extract in parallel.** Once the gate passes, financial-extractor, estimate-extractor, valuation-input-extractor, moat-analyst, risk-analyst, and management-analyst run in parallel. Extractors cite `source_id`; agents emit structured JSON and never calculate.

2. **Build forward scenario.** `forward-estimator` reads actuals and sources and emits assumptions only. Run `project_estimates.py` to produce FY+1..FY+3 revenue and EBIT with `origin: internal`. If sourced estimates are available, inspect its divergence block and flags. Halt on out-of-band growth, margin headroom breach, or unjustified override.

3. **Research synthesis.** thesis-writer and verdict-owner run after extracted facts and estimates are available. AAQS uses default `sourced-only`; internal estimates make criteria 2 and 4 indeterminate unless an explicit allow-internal policy is supplied.

4. **Edit and render.** editor validates schemas, provenance, policy flags, and report warnings; render_report.py produces the final report. Halt if validation or required citations fail.
