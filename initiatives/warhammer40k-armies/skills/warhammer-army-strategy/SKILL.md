---
name: warhammer-army-strategy
description: Choose or compare units and purchase paths for this Warhammer 40,000 Shadow Legion army initiative using current rules, list gaps, synergies, opponent needs, and collection constraints.
---

# Warhammer Army Strategy

This is an initiative-local skill. Use it only for
`initiatives/warhammer40k-armies/`. Its sole objective is unit selection:
adding, removing, retaining, buying, or comparing units and complete support
packages. It is not a general battle-plan, turn-by-turn tactics, or post-game
coaching skill.

## Required context

Read these repository-root paths first:

1. `initiatives/warhammer40k-armies/README.md`
2. `initiatives/warhammer40k-armies/strategy/11th-edition-strategy-options.md`
3. `initiatives/warhammer40k-armies/collection/owned-collection.json`
4. `initiatives/warhammer40k-armies/detachments/Chaos Daemons.compact.txt`
5. The relevant points and army-composition files named by the request

Read `source-rules/core-rules.md` and the compact datasheet extraction only when needed to
resolve a candidate's role, keyword, ability, model count, or leader
relationship. Do not load ignored saved HTML or reproduce licensed rules text.

## Minimum decision inputs

Collect or state:

- battle size, points limit, mission pack/date, Force Dispositions, terrain,
  secondary mode, and Legends/event permission;
- exact current list, progression stage, Warlord, attached leaders,
  must-keep/excluded units, and available removals;
- candidate pool, current official points/version, legal model count, faction,
  detachment eligibility, leader relationship, and ownership/paint status;
- missing jobs: anchor, OC/mission work, screen, speed, reserve pressure,
  anti-armour, anti-infantry, countercharge, or support;
- opponent profile: faction, speed, armour/toughness, ranged reach, melee
  threat, OC, reserves, and scoring plan;
- decision priority: strongest list, learning, theme, painted-only, low
  purchases, or future-proofing.

If a missing field could change the recommendation, ask for it or mark the
result provisional. Do not fill material gaps with a generic tier list.

## Current-rules verification

For current, tournament, or 11th-edition decisions, verify unstable facts
against current official sources before ranking candidates:

- [Chaos Faction Packs](https://www.warhammer-community.com/en-gb/articles/2wzoc1fz/new40k-download-new-chaos-faction-packs-today/)
- [How your army affects your mission](https://www.warhammer-community.com/en-gb/articles/oefzq9fg/new40k-how-your-army-affects-your-mission/)
- [Building an army](https://www.warhammer-community.com/en-gb/articles/95fucn12/building-an-army-in-the-new-edition-of-warhammer-40000/)
- [Munitorum Field Manual: Chaos Daemons](https://mfm.warhammer-community.com/en/chaos-daemons)

Use the current official pack and MFM for rules, points, Detachment Points,
Force Dispositions, unit limits, and leader relationships. Use local files for
collection ownership and initiative design intent. Record the source/version
used and flag conflicts; never present an old local point value as current.

## Selection procedure

1. Define the decision and its objective: add, remove, retain, buy, or compare.
2. Build the minimum input set above and list missing information.
3. Verify Shadow Legion legality before tactical comparison, including Daemon
   Prince and Epic Hero restrictions, permitted Heretic Astartes units,
   allied contingents, unit limits, model counts, leaders, and purchase/removal
   constraints.
4. Identify the largest actual role and scoring gaps in the current list.
5. Create a candidate record for every serious option:

   ```text
   Candidate | current points source/version | legal now? | owned/painted/purchase
   Battlefield job | scoring/denial job | target profile | speed/reserve/OC/durability
   Synergies | required support | what it displaces | redundancy | failure mode
   Next-two-stage fit | confidence | unresolved rules/data questions
   ```

6. Reject hard-gate failures. Rank surviving candidates from 0-5 for role gap,
   mission fit, synergy, matchup fit, independence, resilience/redundancy,
   points efficiency, collection practicality, and progression fit. Explain the
   reasoning; the score is a comparison aid, not an objective power rating.
7. Compare complete packages, including leaders, bodyguards, enhancements,
   required purchases, and the points or unit that must be displaced.
8. Present a preferred choice, a credible alternative, and a lower-cost,
   low-purchase, owned-model, or future-stage alternative when available. State
   what fact would change the recommendation.
9. State the collection, purchase, points, progression, and theme consequences
   without modifying any list or collection file.

## Output contract

Return only the information needed to choose units, under these headings:

- Decision and objective
- Inputs, assumptions, and missing information
- Current-rules and legality gates
- Current list role gaps
- Candidate comparison
- Complete package and opportunity-cost impact
- Recommendation and change conditions
- Progression and collection consequences
- Confidence, unresolved questions, and sources/date checked

Use compact tables for candidate comparison. Separate official rule facts,
local initiative facts, tactical inferences, and player preference. Do not add
deployment instructions, turn-by-turn play plans, CP spending scripts, target
priority lists, or post-game coaching unless the user explicitly changes the
objective.

## Write boundary

By default, return the recommendation in chat and do not edit files. If the
user asks to save it, write only to the exact path they name under this
initiative. Do not modify points, owned collection data, army compositions,
ignored source files, or this strategy book unless explicitly asked.
