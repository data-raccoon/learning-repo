# Forward estimation

Decompose the business into economically meaningful segments. For each segment, reference the latest actual revenue and state a growth rate for FY+1, FY+2, and FY+3. Explain volume, price, retention, backlog, product cycle, or market rationale; do not write projected revenue or EBIT levels. Set the consolidated EBIT-margin trajectory with a reason tied to mix, operating leverage, or investment. List every held-constant item (FX, tax, share count, segment mix, or other unchanged driver).

Default sanity bounds reject growth outside -40% to +40% per year. The consolidated margin may not exceed the best historical margin in the supplied window by more than 300bp, unless `override_sanity_bounds` contains a specific justification. Rationale must be issuer-specific, causal, and period-aware—not a generic optimism statement. All arithmetic belongs to `project_estimates.py`; agents only emit assumptions.


## Internal estimate provenance

Figures emitted by `project_estimates.py` use `origin: "internal"` and a reserved synthetic `source_id` beginning with `internal-` (currently `internal-project-estimates`). These identifiers are intentionally not entries in the source manifest; the verifier exempts them from document referential-integrity checks while enforcing the origin/prefix pairing.


## Internal estimate provenance

Figures emitted by `project_estimates.py` use `origin: "internal"` and a reserved synthetic `source_id` beginning with `internal-` (currently `internal-project-estimates`). These identifiers are intentionally not entries in the source manifest; the verifier exempts them from document referential-integrity checks while enforcing the origin/prefix pairing.


## Internal estimate provenance

Figures emitted by `project_estimates.py` use `origin: "internal"` and a reserved synthetic `source_id` beginning with `internal-` (currently `internal-project-estimates`). These identifiers are intentionally not entries in the source manifest; the verifier exempts them from document referential-integrity checks while enforcing the origin/prefix pairing.
