# Warhammer 40,000 Army Planning

This initiative builds Chaos Daemons army lists for the Shadow Legion detachment
from the owned collection. The repository stores public points data, personal
collection information, the multi-stage list definition, and the scripts
needed to calculate and render that progression.

## Intellectual-property boundary

Saved app pages, extracted unit profiles, core rules, and detachment rules are
kept locally and excluded by the initiative-level `.gitignore`. Do not force-add
those files. The ignore rules cover:

- `source-datasheets/` — saved unit datasheet pages, downloaded assets, and the compact extraction.
- `source-detachments/` — saved detachment pages, assets, and compact detachment rules.
- `source-rules/` — local core-rules reference.

Points values are kept because they are public roster data. The points files do
not reproduce unit profiles or rules text.

## Files

| File or directory | Purpose | Version-control status |
| --- | --- | --- |
| `collection/owned-collection.json` | Owned models, paint status, unit splits, and collection notes. | Tracked |
| `points/chaos-daemons.json` | Public points for current Chaos Daemons datasheets. | Tracked |
| `points/chaos-daemons-legacy.json` | Public points for legacy Chaos Daemons datasheets from the faction-pack PDF. | Tracked |
| `points/chaos-knights.json` | Public points for current Chaos Knights datasheets. | Tracked |
| `points/chaos-space-marines.json` | Public points for current Chaos Space Marines datasheets. | Tracked |
| `detachments/` | Compact, human-readable detachment rules used when validating army compositions. | Tracked |
| `army-compositions/[0-9][0-9]-shadow-legion-*.v1.json` | Ordered multi-stage progression options, each covering 1000, 1250, 1500, 1750, and 2000 points. | Tracked |
| `army-compositions/short-form-army-lists.md` | Human-readable rendering of the multi-stage composition. | Tracked/generated |
| `army-compositions/progression-05-shadow-legion.html` | Spreadsheet-like visual view of progression 5. | Ignored/generated |
| `scripts/warhammer40k-points-engine.py` | Calculates each stage total from the faction/legacy points tables. | Tracked |
| `scripts/generate-short-army-lists.py` | Renders the multi-stage composition into the short-form Markdown file. | Tracked |
| `scripts/generate-progression-html.py` | Renders a selected progression JSON file into a self-contained HTML matrix. | Tracked |
| `scripts/extract_datasheets.py` | Local extractor for saved datasheet HTML. It writes the ignored compact profile file under `source-datasheets/` and preserves local PDF-derived profile records. | Tracked; run locally |
| `strategy/11th-edition-strategy-options.md` | Strategy options book for the current Shadow Legion collection and staged lists. | Tracked |
| `skills/warhammer-army-strategy/SKILL.md` | Initiative-local 11th-edition strategy analysis prompt. | Tracked |
| `strategy/05-shadow-legion-how-to-play.md` | Practical play guide for the finalized progression 5 army. | Tracked |
| `strategy/shadow-legion-purchase-options.md` | Purchase options for improving the Shadow Legion collection. | Tracked |
| `source-rules/core-rules.md` | Local core-rules reference. | Ignored |

## Progression constraints

The current game plan uses 1000, 1250, 1500, 1750, and 2000-point stages.
Each transition may remove at most two existing units, and each progression may
add at most three purchased units to the collection. Existing unpainted models
do not count against the purchase limit.

Progression filenames use a zero-padded ordinal prefix (`01-`, `02-`, `03-`)
to encode their organizational order. Alphabetic sorting of the filenames must
therefore produce the intended progression order.

A stage must not be left with a 20-point shortfall. Close that gap with a legal
enhancement or an owned-unit swap before accepting the list. The current
Bloodthirster Monster and Cohort progression fills its 1500- and 2000-point
stages exactly with Mantle of Gloom (Aura) and, at 2000, a Furies-for-Nurglings
swap. That progression's purchase options exclude Be'lakor and Soul Grinder.

Shadow Legion's army-construction rule must be checked before selecting units:
it forbids DAEMON PRINCE units and EPIC HERO units except Be'lakor, and its
Heretic Astartes allowance is limited to the named Thralls of the First Prince
datasheets in the local detachment reference. Karanak is an EPIC HERO, so it is
not a valid Shadow Legion choice. The `04-` progression applies these limits.

## Unit ordering ruleset

The short-form renderer treats ordering as presentation metadata, not a game
rule. Current lists without metadata retain their JSON array order. For future
lists, add an optional `display` object to each unit and use these fields:

```json
"display": {
  "detachment_order": 10,
  "group_order": 30,
  "package_order": 10,
  "member_order": 10
}
```

Use the following rules when assigning those values:

1. Keep each detachment in one contiguous block. Set `detachment_order` in
   tens: the primary detachment first, then additional detachments, then allied
   or Agents-of-the-Imperium contingents. Never interleave detachments.
2. Put the Warlord's attached package first within the primary detachment. A
   package is bodyguard unit, attached leader or leaders, then each leader's
   enhancement immediately below that leader. Give every member of the
   package the same `group_order` so the package remains contiguous.
3. Put other attached packages next, using the same bodyguard-then-leader
   sequence. Keep each package together even when its members have different
   battlefield roles by giving the package one shared `group_order`.
4. Order independent units by `group_order`, using this stable scale:
   `10` independent Characters, `20` Battleline and objective units, `30`
   Transports, `40` mobility and mission units, `50` melee pressure, `60`
   ranged and fire support, `70` Monsters, Vehicles and War Engines, `80`
   Fortifications, and `90` other units.
5. Use `package_order` to order packages inside a group and `member_order` to
   order members inside a package. Number repeated units explicitly rather than
   relying on alphabetical order.
6. Do not sort by points, model count, paint status, faction, or unit name.
   Those values can change or hide the army's intended battlefield structure.

The renderer sorts by `detachment_order`, `group_order`, `package_order`, and
`member_order`, with the original JSON position as a final tie-breaker. If a
unit has no `display` object, its existing source-array position is preserved.

## Workflow

Keep saved datasheet HTML under `source-datasheets/` and run the extractor locally:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\warhammer40k-armies\scripts\extract_datasheets.py
```

Calculate all stages from the faction/legacy public points tables:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\warhammer40k-armies\scripts\warhammer40k-points-engine.py
```

Render the list index after adding or changing army compositions:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\warhammer40k-armies\scripts\generate-short-army-lists.py
```

The points engine reads only the multi-stage options file and does not rewrite
the public points tables.
