# Patch specification: `render_report.py`

**Insertion point:** report header/assumptions callout, after the existing data-quality notices. If any criterion 2 or 4 has `estimate_origin: internal` or `mixed`, render a visually distinct warning block titled **Internal estimates used** with the estimate policy and a sentence that internal projections are analyst assumptions, not sourced consensus. Use the existing warning palette and no emoji beyond the established ✅/❌ convention.

**Insertion point:** criterion-card renderer. For criteria 2 and 4, append an origin label (`Guidance`, `Consensus`, or `Internal estimate`; use `Mixed` for mixed origin) beside the criterion title. If `status` is `indeterminate`, render “Indeterminate — sourced-only policy” rather than a score.

**Insertion point:** after the valuation/estimate comparison section, conditional on top-level `divergence`. Render a “Projection divergence” subsection with metric/year rows for internal value, sourced value, relative difference, and a prominent flag when `flag: true`.
