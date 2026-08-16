# Tabletop Campaign Studio agent pack

A portable, model- and IDE-neutral workflow pack for human-controlled tabletop
campaign management. It supports campaign setup, session preparation,
post-session reconciliation, continuity review, and narrow rules research.

The pack contains inert role and workflow definitions. It does not run a model,
act as the GM, simulate players, or make campaign records canonical by itself.
An execution harness combines a selected entry point with a bounded task,
explicit context, write roots, tools, and limits.

## Minimal team

| Role | Owns | Does not own |
|---|---|---|
| Campaign Architect | Premise, pressures, factions, locations, open world questions | Player choices, safety boundaries, session outcomes |
| Session Producer | One session's opening situation, likely pressures, questions, and reusable details | A fixed plot or predicted player decisions |
| Continuity Curator | Proposed recaps, consequences, links, and contradiction reports | Silent canon changes or invented motives |
| Rules Librarian | One cited rules question and its confidence | Table authority or uncited rule invention |

## Entry points

- `start-campaign` coordinates the approved setup workflow.
- `run-session-cycle` coordinates preparation and post-session maintenance.
- `initialize-campaign`, `prepare-session`, `process-session-notes`,
  `audit-continuity`, and `research-ruling` are independently callable skills.

## State boundary

Reusable procedures live in this pack. Durable campaign state belongs in a
separate campaign workspace, such as `initiatives/<campaign-id>/`. The supplied
system-neutral record contract defines the expected concepts without requiring
one game system. Optional profiles map those concepts to a system's vocabulary.

The initial Daggerheart profile supports the template at
`initiatives/daggerheart-rpg-template/`. It provides terminology and
source-handling guidance, not a copy of the game's rules.

## Safe recurring cycle

1. A human selects the next objective and supplies current campaign context.
2. Session preparation produces a bounded draft for human approval.
3. Humans run the game; no worker controls live play.
4. Raw notes are transformed into a proposed change set.
5. A human accepts, edits, or rejects each canonical change.
6. Continuity review checks the accepted state before the next preparation.

## Verification

From the repository root:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m unittest discover -s agent-packs\tabletop-campaign-studio\tests -v
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" agent-packs\validate.py
```
