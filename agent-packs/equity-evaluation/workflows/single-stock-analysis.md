# Single-stock analysis
Stages: extraction, metrics, valuation, AAQS, analyst prose, editorial review, verdict. Run deterministic scripts in this order:

```sh
python3 scripts/compute_metrics.py --in tests/fixtures/sap-2024.financials.json --out /tmp/metrics.json
python3 scripts/compute_valuation.py --in tests/fixtures/sap-2024.valuation-inputs.json --metrics /tmp/metrics.json --estimates tests/fixtures/sap-2024.estimates.json --out /tmp/valuation.json
python3 scripts/compute_aaqs.py --in /tmp/metrics.json --estimates tests/fixtures/sap-2024.estimates.json --criteria resources/aaqs-criteria.json --valuation /tmp/valuation.json --out /tmp/aaqs.json --self-check
python3 scripts/render_report.py --metrics /tmp/metrics.json --aaqs /tmp/aaqs.json --valuation /tmp/valuation.json --template resources/analysis-template.md --disclosure resources/disclosure-notice.md --out examples/sap-2024-report.md
```
