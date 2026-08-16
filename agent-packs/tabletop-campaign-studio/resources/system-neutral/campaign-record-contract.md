# Campaign record contract

## Ownership

- Humans own consent, safety, player intent, canon acceptance, and table rulings.
- The campaign workspace owns durable campaign state.
- This pack owns only reusable procedures and vocabulary mappings.
- Raw notes are evidence and remain distinct from accepted canonical records.

## Minimum record classes

| Record | Purpose | Required discovery path |
|---|---|---|
| Root instructions | Local authority, discovery, privacy, and editing rules | Campaign root |
| Campaign summary | Promise, current situation, active threads, party snapshot | Campaign root |
| Safety agreement | Shared boundaries, tools, and accommodations | Safety index |
| World records | Premise, locations, factions, and lasting changes | World index |
| Cast records | Player-authorized character context and recurring NPCs | Cast index |
| Session records | Preparation, evidence, decisions, recap, and next signals | Session index |
| Scene records | Reusable situations, pressures, stakes, and consequences | Scene index |
| Rules records | Open questions, citations, and table rulings | Rules index |
| Asset catalogue | Provenance and permissions for campaign media | Asset index |

## Record rules

- Assign one stable identity and one canonical leaf file to each recurring entity.
- Link every leaf from its nearest index.
- Separate player-known information from GM-only information.
- Attribute facts established during play to a session or supplied evidence.
- Preserve history when facts or rulings are superseded.
- Represent uncertainty explicitly; do not fill blanks for cosmetic completeness.
- Keep published rules and private source material outside campaign records;
  store concise citations instead.

## Change protocol

1. Identify the evidence and affected exact files.
2. Draft a change set without mutating canon.
3. Obtain the required human or player approval.
4. Apply the accepted changes and update indexes atomically.
5. Audit links, chronology, knowledge boundaries, and active threads.
