# Data Raccoon / Data Janitor — Style System

Brand and template files derived from `data-raccoon-style-guide.md`, the single source of truth for colors, type, and voice. All files below implement the same tokens — update the master guide first, then propagate changes downstream.

## Files

| File | Purpose |
|---|---|
| `data-raccoon-style-guide.md` | **Master reference.** Concept, voice, color tokens, type scale, motifs, layout rules. Start here. |
| `data-raccoon-beamer-template.tex` | Beamer (`.tex`) presentation template. Compile with `xelatex` (needed for Plex fonts). Includes title/section slides and 4 callout environments. |
| `data-raccoon-info-template.html` | Standalone HTML info-page template (hero, cards, table, callouts, dark-mode toggle). |
| `data-raccoon-styles.css` | External stylesheet for the HTML template. Same color/font tokens, light + dark mode. |
| `_data-raccoon-quarto.scss` | Quarto **HTML** theme. Reference in YAML via `theme: [cosmo, _data-raccoon-quarto.scss]`. Remaps Quarto's native callouts to brand callouts. |
| `data-raccoon-pdf.tex` | Quarto **PDF** header-include (not Beamer). Reference via `include-in-header: data-raccoon-pdf.tex`. Matching fonts, colors, tables, callouts. |
| `example.qmd` | Minimal demo wiring the two Quarto files together — render this first to sanity-check both formats. |

## Quick use

- **Slides:** `xelatex data-raccoon-beamer-template.tex` (run twice)
- **Static HTML page:** open `data-raccoon-info-template.html` (loads `data-raccoon-styles.css` automatically)
- **Quarto docs:** copy the YAML block from `example.qmd` into your own `.qmd`, then `quarto render`

## Note

None of these files have been compiled/rendered in the environment they were built in (no TeX/Quarto engine available) — only structurally validated (brace/environment balance, required blocks present). Render locally and report any errors for a quick patch.
