# Patch specification: `compute_aaqs.py`

**Insertion point:** argparse construction in the CLI/main section, alongside existing score-policy flags. Add `--estimate-policy {sourced-only,allow-internal}`, default `sourced-only`. Pass the parsed value into the criterion evaluation function.

**Insertion point:** the criterion evaluation loop, immediately before criteria 2 (3-year-forward revenue/EBIT CAGR) and 4 (3-year-forward stability/forward criterion) consume estimate figures. Read the per-figure `origin`; treat missing origin as a schema error. Under `sourced-only`, if any required estimate is `internal`, emit `status: "indeterminate"` and do not assign a numeric score. Under `allow-internal`, score normally but set `flagged: true`. Sourced `guidance` and `consensus` figures score normally.

**Expected output shape for each affected criterion:**
```json
{"criterion": 2, "status": "indeterminate", "score": null, "estimate_origin": "internal", "estimate_policy": "sourced-only", "flagged": false}
```
When allowed: `status: "scored"`, numeric `score`, `estimate_origin: "internal"`, `estimate_policy: "allow-internal"`, `flagged: true`. For mixed figures, use `estimate_origin: "mixed"`; flag if any internal figure is used. Preserve all existing AAQS fields for unaffected criteria.
