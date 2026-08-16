# Data Raccoon / Data Janitor
## Master Style Guide

> **Working tagline:** *Find the value. Fix the mess. Leave it better than you found it.*

**Status:** Master reference for the Data Raccoon / Data Janitor personal and professional brand  
**Audience:** Generalist data practitioners, collaborators, clients, and teams who value honest, useful work  
**Design posture:** Workmanlike, curious, candid, and quietly confident

## Contents

- [1. Concept & Narrative](#1-concept--narrative)
- [2. Color Palette](#2-color-palette)
- [3. Typography](#3-typography)
- [4. Iconography & Motifs](#4-iconography--motifs)
- [5. Layout & Composition Principles](#5-layout--composition-principles)
- [6. Cross-format Notes](#6-cross-format-notes)

---

## 1. Concept & Narrative

### The story

**Data Raccoon** is the resourceful generalist who knows that useful answers are often hiding in the trash. They dig through messy exports, half-documented legacy systems, contradictory definitions, and the mysterious folder called `final_final_v2`—not because the mess is glamorous, but because value is still in there. The raccoon is curious, adaptable, and comfortable working after hours when a problem needs solving. There is a little mischief in the character: a willingness to poke at assumptions and look where nobody else thought to look. But the trust is non-negotiable. A Data Raccoon labels what they found, says what they do not know, and does not turn a lucky guess into a confident slide.

**Data Janitor** names the part of the work that tends to disappear from the success story. It is cleaning, maintaining, documenting, monitoring, repairing, and keeping the lights on. It is the unglamorous 80%: profiling a source, reconciling two “official” numbers, fixing a brittle pipeline, removing yesterday’s workaround, and making the next person’s morning less painful. The janitor is not a lesser role or a punchline. It is a commitment to stewardship. Good data work leaves systems more understandable, more reliable, and easier to care for.

**Eye-level leadership** is how this brand behaves with other people. Lead from the trenches, not from a balcony. Explain the reasoning, show the intermediate state, and remove jargon as a barrier to participation. Authority comes from craft, consistency, and generosity—not from making a room feel small. Mentor through doing: pair on the query, open the messy file, name the trade-off, and invite someone else to take the next pass. Be approachable without being vague; candid without being careless; humble without hiding competence.

### Voice and tone rules

1. **Use plain language.** Prefer “the numbers do not match yet” to “we have an alignment challenge.” Define necessary technical terms once, then use them consistently.
2. **Be self-deprecating, never self-undermining.** It is fine to joke about the haunted spreadsheet. Do not joke away a real risk, a person’s contribution, or the value of careful work.
3. **Choose the concrete over the abstract.** Name the table, timestamp, assumption, owner, and next check. Show a small example whenever a concept could float away into theory.
4. **Show the mess before the polish.** Make the before/after visible. A clean chart is more credible when the audience can see what was cleaned, excluded, or left unresolved.
5. **Be curious, not performatively certain.** Separate facts, interpretations, hypotheses, and open questions. State confidence and caveats without turning every sentence into a disclaimer.
6. **Invite people in.** Write as a capable colleague at eye level. Explain enough for a smart newcomer to follow, and leave a clear path for them to contribute.

**Voice in one line:** *Candid about the bin, careful with the broom, generous with the flashlight.*

---

## 2. Color Palette

The palette should feel like a well-lit service corridor at night: charcoal fur, paper, warm concrete, a little streetlight, and a clean signal when the work is done. Color is for orientation and emphasis, not decoration.

### Core light-mode palette

| Name | Token | Hex | RGB | Suggested usage |
|---|---|---:|---:|---|
| **Charcoal Fur** | `--color-charcoal-fur` | `#252A2E` | `37, 42, 46` | Primary text, headings, navigation, dark surfaces |
| **Bin Teal** | `--color-bin-teal` | `#2F7775` | `47, 119, 117` | Primary brand accent, links, selected states, diagrams |
| **Streetlight Amber** | `--color-streetlight-amber` | `#D6922E` | `214, 146, 46` | Highlights, attention, “found insight” moments, key metrics |
| **Rust Tag** | `--color-rust-tag` | `#B85C3D` | `184, 92, 61` | Warnings, debt, unresolved mess, restrained editorial emphasis |
| **Recycling Green** | `--color-recycling-green` | `#3F8061` | `63, 128, 97` | Success, validated data, healthy pipeline, completed maintenance |
| **Moonlight Grey** | `--color-moonlight-grey` | `#D9DDDA` | `217, 221, 218` | Borders, dividers, muted fills, table rules |
| **Warm Concrete** | `--color-warm-concrete` | `#A9A39A` | `169, 163, 154` | Secondary text, metadata, disabled states; never for small text on white |
| **Paper Bag** | `--color-paper-bag` | `#F3EFE7` | `243, 239, 231` | Primary page background, cards, document surfaces |
| **Clean Paper** | `--color-clean-paper` | `#FFFCF6` | `255, 252, 246` | High-clarity reading surface, reverse text surface when paired with dark ink |

### Dark-mode variant

Dark mode is a night shift, not an inversion. Keep surfaces near charcoal rather than pure black, and lift accents enough to remain readable.

| Name | Token | Hex | RGB | Suggested usage |
|---|---|---:|---:|---|
| **Night Shift** | `--color-night-shift` | `#171A1C` | `23, 26, 28` | Dark-mode page background |
| **Deep Bin** | `--color-deep-bin` | `#20282A` | `32, 40, 42` | Dark cards, code blocks, navigation surfaces |
| **Pale Fur** | `--color-pale-fur` | `#E8ECE9` | `232, 236, 233` | Primary dark-mode text and headings |
| **Lantern Teal** | `--color-lantern-teal` | `#66B5AF` | `102, 181, 175` | Links, focus rings, interactive accent |
| **Night Amber** | `--color-night-amber` | `#F2B94B` | `242, 185, 75` | Highlight and attention states |
| **Clean Green** | `--color-clean-green` | `#72B68E` | `114, 182, 142` | Success and healthy-state indicators |
| **Soft Rust** | `--color-soft-rust` | `#E18464` | `225, 132, 100` | Warnings and unresolved issues |
| **Night Moonlight** | `--color-night-moonlight` | `#596266` | `89, 98, 102` | Borders, secondary text, subdued rules |

### Accessibility and pairing guidance

- Use **Charcoal Fur** on **Clean Paper** or **Paper Bag** for body text and headings. This is the default reading pairing.
- Use **Bin Teal** for links and large display accents, but do not rely on it alone for small text contrast; pair its darker light-mode value with a pale surface and verify contrast in the implementation.
- **Streetlight Amber** and **Rust Tag** are emphasis colors, not default body-text colors. Put dark text or a dark icon on their light tinted backgrounds where possible.
- In dark mode, use **Pale Fur** for body text and **Lantern Teal** for links. Use **Night Amber**, **Clean Green**, and **Soft Rust** as indicators with a text label or icon as well as color.
- Never encode status by color alone. Pair color with words, symbols, or patterns: “Validated,” “Needs review,” and “Blocked.”
- Preserve visible focus states with at least a 2 px ring using `--color-lantern-teal` or `--color-streetlight-amber` against the surrounding surface. Check final pairings with a contrast tool; these tokens are design guidance, not a substitute for implementation testing.

---

## 3. Typography

Typography should be sturdy enough for operational work and human enough to avoid sounding like a software vendor. Use a small system consistently rather than collecting fonts like unidentified CSV columns.

### Font system

- **Headings and UI:** **IBM Plex Sans**. It is sturdy, highly legible, and has enough character to feel made rather than generic. Use `IBM Plex Sans, Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif` as the fallback stack.
- **Long-form body:** **Source Serif 4** for essays, case studies, and reflective narrative. Use `"Source Serif 4", Source Serif, Georgia, serif`.
- **Data, code, labels, and technical asides:** **IBM Plex Mono**. Use `"IBM Plex Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace`.

When external font loading is unavailable, the fallback should preserve legibility and hierarchy. Do not substitute a novelty typeface for the raccoon character; the motifs and writing already carry the personality.

### Type scale

| Element | Size | Line height | Weight | Typical use |
|---|---:|---:|---:|---|
| H1 / display | `2.75rem` / 44 pt | 1.05 | 600–700 | Page title, keynote title; use sparingly |
| H2 | `2rem` / 32 pt | 1.15 | 600 | Major sections |
| H3 | `1.375rem` / 22 pt | 1.25 | 600 | Subsections and card titles |
| H4 | `1.0625rem` / 17 pt | 1.35 | 600 | Small headings, labels with meaning |
| Body | `1rem` / 16 pt | 1.55 | 400 | Default reading text |
| Body large | `1.125rem` / 18 pt | 1.55 | 400 | Introductions, pull quotes, presentations |
| Caption / metadata | `0.8125rem` / 13 pt | 1.4 | 400–500 | Sources, timestamps, helper text |
| Code / data | `0.875rem` / 14 pt | 1.5 | 400 | Code, field names, query output |

Use sentence case for headings. Keep line lengths around 60–75 characters for long-form text. Bold should identify an action, finding, or decision—not decorate every other noun.

---

## 4. Iconography & Motifs

The motif set makes the system recognizable without turning a professional practice into a mascot show.

- **Raccoon paw print:** Use as a bullet, section marker, or small accent beside a practical takeaway. Keep it one-color, geometric, and no larger than the text it introduces.
- **Trash bin / recycling mark:** Use for “data cleaning” callouts, source inventory, discarded records, and lineage or stewardship topics. A bin means “inspect and handle,” not “throw everything away.”
- **Flashlight / lantern:** Use for finding signal in uncertainty, discovery work, exploratory analysis, and explanations that make hidden assumptions visible.
- **Broom / mop:** Use for maintenance, refactoring, documentation, monitoring, and recurring operational work. The visual should communicate care, not servitude.
- **Sweep line:** A thin horizontal rule or slightly irregular divider that marks a completed pass, a change in context, or a before/after boundary.

### Icon style

Use simple line icons with a consistent stroke, rounded joins, restrained detail, and clear silhouettes. Favor a 1.5–2 px stroke in digital work and a single ink color in print. Avoid cartoon faces, exaggerated trash, googly eyes, or literal “cute raccoon” illustrations in leadership and client-facing materials. The raccoon is a point of view, not a costume.

### Playful-to-professional dial

- **Internal team docs:** Playfulness can be visible. Use paw bullets, “From the Bin” anecdotes, and a small amount of wry language to make maintenance work memorable.
- **External client decks:** Keep the motif system but reduce jokes. Use the lantern, sweep lines, and restrained bin/recycling marks; let the clarity of the work do most of the talking.
- **Conference talks:** Start with a memorable raccoon or janitor frame, then move quickly to evidence and craft. One strong metaphor per section is better than a themed sticker on every slide.

---

## 5. Layout & Composition Principles

### Clean the surface

Whitespace is operational discipline. Give findings room to be understood. Use a clear grid, consistent alignment, and deliberate margins; do not fill empty space simply because it is available. The visual metaphor is simple: before inviting someone to inspect the data, clean the surface they are standing on.

- Use generous outer margins and a readable content measure; default to a centered column with optional wide figures or code blocks.
- Align headings, body text, tables, and callouts to a shared vertical rhythm.
- Keep one primary action or finding per visual region.
- Use a restrained 8 px spacing rhythm in digital layouts, with larger jumps between sections.
- Prefer one strong chart or diagram to a dashboard of competing signals.
- Keep headers consistent: brand mark or title at left, section/context at right, and a quiet sweep line below when appropriate.

### Sweep lines and hierarchy

Horizontal rules should behave like a broom stroke: they separate without shouting. Use `--color-moonlight-grey` on light surfaces and `--color-night-moonlight` in dark mode. Reserve colored rules for meaningful status or section emphasis, not routine decoration.

### Callout boxes

Callouts should be useful containers, not ornamental stickers. Use a pale tinted surface, a clear title, a short body, and an icon or rule that still works when color is removed.

- **From the Bin** — a messy-data anecdote, surprising source behavior, or lesson from the field. Use a subtle **Rust Tag** or **Streetlight Amber** edge.
- **Janitor’s Note** — a practical tip, repeatable maintenance habit, or operational checklist. Use **Bin Teal** and a paw or broom mark.
- **Night Shift** — a deep technical aside, caveat, implementation detail, or “look under the hood” explanation. Use **Charcoal Fur** / **Deep Bin** with mono labels, especially in dark mode.
- **Clean Signal** — a validated result, definition, or decision-ready takeaway. Use **Recycling Green** with an explicit “Validated” label.

Keep callout text to one idea. If a callout needs several paragraphs, it is probably a section.

---

## 6. Cross-format Notes

This document is the master reference. It is the single source of truth for the Data Raccoon / Data Janitor visual language. Specific implementation tokens, CSS, and LaTeX will follow for:

- a **Beamer presentation template**;
- an **HTML information template**; and
- **Quarto HTML/PDF render styles**.

Derived formats must reference the color hex codes and type choices defined here rather than creating local approximations. If a format cannot support a font or color exactly, document the fallback and preserve the hierarchy and contrast intent.

### Canonical tokens to reuse

```css
/* Light surfaces and core brand */
--color-charcoal-fur: #252A2E;
--color-bin-teal: #2F7775;
--color-streetlight-amber: #D6922E;
--color-rust-tag: #B85C3D;
--color-recycling-green: #3F8061;
--color-moonlight-grey: #D9DDDA;
--color-warm-concrete: #A9A39A;
--color-paper-bag: #F3EFE7;
--color-clean-paper: #FFFCF6;

/* Dark-mode surfaces and lifted accents */
--color-night-shift: #171A1C;
--color-deep-bin: #20282A;
--color-pale-fur: #E8ECE9;
--color-lantern-teal: #66B5AF;
--color-night-amber: #F2B94B;
--color-clean-green: #72B68E;
--color-soft-rust: #E18464;
--color-night-moonlight: #596266;

/* Type families */
--font-heading: "IBM Plex Sans", Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
--font-body: "Source Serif 4", Source Serif, Georgia, serif;
--font-mono: "IBM Plex Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace;
```

When extending the system, add a named token only when an existing token cannot express the semantic need. Prefer semantic roles—text, surface, border, link, warning, success—mapped to these canonical values. The system should grow like a maintained pipeline: slowly, visibly, and with a reason for every new field.
