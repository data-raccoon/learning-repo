# Model Execution Harness v3

V3 is an initiative controller, not a lifecycle CLI. Its public commands are:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" harness.py status initiatives/mc-mod-core --repo ..
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" harness.py run initiatives/mc-mod-core --repo ..
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" harness.py approve initiatives/mc-mod-core --task task-id --repo ..
```

Each initiative owns one `orchestration.json` with `v: 3`, an ID, and bounded
task entries. A task entry has an ID, state, optional blocker, and the bounded
task definition. Task targets must equal the initiative directory.

Use [`orchestration.schema.json`](orchestration.schema.json) as the
machine-readable contract and [`examples/orchestration.json`](examples/orchestration.json)
as the canonical envelope example. Every task entry contains exactly `id`,
`state`, `task`, and `blocked`; the bounded v2 definition is nested under
`task`. Valid states are `ready`, `completed`, and `blocked`. The controller
rejects missing dependency references and dependency cycles.

`run` selects exactly one dependency-eligible `ready` task and performs the
complete validation, model execution, external evidence persistence, and
independent gate. It derives worker identity and evidence location itself. A
passing run becomes `completed`; a failed run becomes `blocked`. A human uses
`approve` only after correcting a blocked task to allow another attempt.

Evidence is stored under `.orchestration/evidence/<initiative>/<task>/<run-id>`.
It is not an input to routine operation. No `NEXT-STEP.json`, packet command,
manual evidence path, worker flag, profile flag, or shell probing is public.

The runtime continues to enforce selected registered profiles, one target,
exact write roots, admitted command vectors, durable trajectories, complete-diff
audits, and independent verifiers.

Worker tasks are additionally capped at 12 context references, 80,000 aggregate
referenced source characters, 456,000 cumulative tokens, and 24 tool turns.
Vibe injects applicable `AGENTS.md` instructions, so task context must not list
them again. Existing whole-file rewrites use `replace_file`; `write_file` is
exposed only for new targets, and generic shell tools are unavailable.

`model_context_tokens` limits the live working window and compaction threshold.
`model_session_tokens` limits Vibe's cumulative prompt-plus-completion counter
across all turns; cached prompt tokens still count toward that stop limit even
though they are billed at a lower rate. The controller recovers actual prompt,
cached, completion, cumulative, live-context, turn, and tool counts from Vibe's
session metadata when abnormal exit leaves the JSON trajectory empty.

A token-limit failure cannot be retried by increasing limits alone. `approve`
requires a changed task shape, such as smaller context or corrected tools.

## Verification

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m unittest discover -s tests -v
```
