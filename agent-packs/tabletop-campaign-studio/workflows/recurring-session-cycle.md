# Workflow: Recurring session cycle

## Outcome

Maintain a responsive, traceable campaign from one human-run session to the next.

## Sequence

1. **Select intent:** The human GM identifies one upcoming session, player-stated
   direction, duration, and preparation boundary.
2. **Prepare:** Session Producer uses `prepare-session` and writes only the exact
   admitted session and scene drafts.
3. **Approve:** The GM reviews safety, assumptions, mechanical references, and
   unwanted plot commitments.
4. **Play:** Humans run the session. Workers do not control live play or infer
   decisions from absence.
5. **Reconcile:** Continuity Curator uses `process-session-notes` to produce a
   recap and proposed canonical change set.
6. **Accept canon:** The human controller accepts, edits, or rejects each change;
   player-character changes require player-approved evidence.
7. **Research:** Rules Librarian uses `research-ruling` only for selected open
   questions and returns cited proposals.
8. **Audit:** Use `audit-continuity` after materialization; route each repair to
   one owner and retain unresolved ambiguity.
9. **Close:** Update the campaign summary, active threads, and next-session signal.

## Gates

- Do not prepare from unaccepted post-session proposals.
- Do not allow two workers to write the same file concurrently.
- Do not close the cycle with an unindexed new entity or an uncited claimed rule.

## Completion evidence

- Approved session draft and final recap.
- Accepted file-by-file canonical changes.
- Continuity findings and disposition.
- Remaining open rules questions and next-session intent.
