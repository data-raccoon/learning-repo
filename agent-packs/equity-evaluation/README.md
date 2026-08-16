# equity-research increment pack v1.1.0

This is a self-contained increment for `equity-research` v1.0.0, the ALLE-AKTIEN-style stock research pack. It adds source acquisition and an internal forward-estimation path while preserving the rule that agents never do arithmetic: Python scripts compute metrics, valuations, AAQS, and projections.
This directory contains the complete v1.1.0 equity-evaluation agent pack, including its agents, skills, workflows, schemas, scripts, fixtures, examples, and tests.

## What is new
- **Stage zero:** `source-acquirer` resolves, downloads, verifies, hashes, and manifests source documents before extraction.
- **Forward assumptions:** `forward-estimator` emits assumptions only; `project_estimates.py` performs projection arithmetic.
- **Provenance:** estimates require per-figure `origin` (`guidance`, `consensus`, or `internal`), `source_id`, and `as_of`.
  Internal figures use a reserved `source_id` beginning with `internal-` (for example, `internal-project-estimates`); these synthetic identifiers are not manifest documents and must be paired with `origin: "internal"`.
  Internal figures use a reserved `source_id` beginning with `internal-` (for example, `internal-project-estimates`); these synthetic identifiers are not manifest documents and must be paired with `origin: "internal"`.
  Internal figures use a reserved `source_id` beginning with `internal-` (for example, `internal-project-estimates`); these synthetic identifiers are not manifest documents and must be paired with `origin: "internal"`.
- **Gates and policy:** source integrity is checked by `verify_sources.py`; AAQS defaults to strict `sourced-only` (see patch spec).

## What changed
Merge the files in this directory into the v1.0.0 pack, replacing `schemas/estimates.schema.json` and applying the two human-readable patch specs to the existing scripts. Add the two agents, skills, workflow, fixtures, and utility scripts at the matching paths. Do not overwrite existing v1.0.0 files except the amended estimates schema and the explicitly described patches.

## Stage-zero gate
Run acquisition first. The pipeline may proceed only after `verify_sources.py` confirms document hashes, ten-year fiscal-year coverage, cache freshness, and source references. Wrong-document failures (identity, period, or document type) stop the pipeline before extraction; a misread number is an extraction QA failure and is handled later.

The included SAP manifest intentionally omits required years so the captured verification example demonstrates a real coverage gate failure. It is a fixture for testing the gate, not a production-ready source set.

## Migration from v1.0.0
`estimates.json` now requires `origin` on every figure, plus `source_id` and `as_of`. Update all existing fixtures and generated estimates. Use `guidance` or `consensus` with a manifest source for sourced figures; use `internal` only for outputs from `project_estimates.py`. Review AAQS consumers: the default `sourced-only` policy treats internal estimates as indeterminate for criteria 2 and 4.
