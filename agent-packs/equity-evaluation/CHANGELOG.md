# Changelog

## 1.1.0

### Added
- Stage-zero source acquisition, identity verification, immutable filing caching, and source manifests.
- Internal forward-estimation agent and deterministic `project_estimates.py`.
- Source and assumption schemas, provenance fields, workflow, and reporting patch specifications.

### Changed
- Estimates carry per-figure origin, source reference, and as-of date.
- AAQS integration is strict by default: internal estimates do not silently score criteria 2 and 4.

### Migration
Update every existing `estimates.json` figure with `origin`, `source_id`, and `as_of`; populate `sources.json` before using sourced origins. Apply the AAQS and report-renderer patch specs.
