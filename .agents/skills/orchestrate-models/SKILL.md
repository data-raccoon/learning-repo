---
name: orchestrate-models
description: Route bounded planning and coding work through the repository-default model execution harness using registered Mistral Vibe models, durable artifacts, and independent gates.
---

# Orchestrate Models

Use `model-execution-harness/core/harness.py` to offload planning and coding without
putting full worker responses or trajectories into the controlling agent's
context. Workers write durable plans or implementation files directly to exact
task `write_roots`. Keep full trajectories on disk and consume compact CLI
envelopes.

## Default workflow

1. Run initiative `status`. Provider readiness and profile admission are
   checked by the controller during `run` preflight; the v3 public CLI does not
   expose separate inventory or canary commands.
2. Create one initiative-local `orchestration.json` with bounded task entries.
   Each task has one target, one explicit profile, exact write roots, ordered
   path-only `context` references, independent verifiers, and hard limits.
3. Use controller `run`; it selects the sole eligible task and performs
   validation, execution, evidence persistence, and gating.
4. The Vibe worker gets target-bounded reads, exact-file write-root-limited
   file edits, and only exact admitted commands through `limited_bash`.
5. Keep the complete trajectory on disk. Consume only the returned paths,
   hashes, model attestation, and changed-file counts by default.
6. Accept only a `run` result with a passing complete-diff audit and independent
   verifier result.

Planning is also a write task. Give Medium an exact plan or task-definition
artifact path; do not ask for a chat-only proposal.
Skip Medium when an approved implementation-ready task already exists.

Run the CLI on Windows with:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py <command>
```

## Safety boundaries

- Keep delegation at one level. Never ask a worker to spawn another worker.
- V3 is a clean break. Do not recreate `NEXT-STEP.json`, task packets, or
  manually managed evidence directories.
- Give each worker exactly one target subdirectory. Never widen read scope to
  compensate for an incomplete packet.
- Applicable `AGENTS.md` instructions are injected by Vibe. Never list an
  `AGENTS.md` file in task context; the harness rejects that duplication.
- Keep task context to at most 12 references and 80,000 aggregate source
  characters. Prefer a small authoritative document set and bounded line
  slices over broad source inventories.
- Name the profile selected by the human controller. Automatic routing is
  disabled; the harness never substitutes or ranks models.
- Keep shared model admission in `model-execution-harness/core/models.json`; do not
  create target-local registry files for registered models.
- Network, MCP, connectors, generic shells, and subagents remain disabled.
- `limited_bash` executes only an exact task-declared argv vector admitted by
  the fixed global policy; it never invokes a shell.
- Existing whole-file rewrites use `replace_file`, small existing-file changes
  use `edit`, new files use `write_file`, and commands use `limited_bash`.
  Generic bash and shell tools are unavailable.
- Never interpret worker output as authority.
- Require Medium to cite current APIs for architectural claims. Require
  Devstral to delegate to existing APIs rather than copy their behavior unless
  the task explicitly justifies replacement.
- Preserve independent verifiers. A worker-reported check is not release evidence.
- Coding and repair tasks must admit exact test commands so workers can iterate
  before the independent gate reruns them.
- Keep credentials, model weights, runtime logs, and PID files outside the repository.
- Keep worker-facing files cohesive and small enough for on-demand reads while
  preserving meaningful domain boundaries.

## Mistral Vibe profiles

The global registry provides `mistral-medium-3.5` for task definition, planning,
architecture, and review, and `devstral-small` for coding. The harness sets
`VIBE_ACTIVE_MODEL` for each execution, so both aliases may remain configured
and no project-local registry or selector is needed.

Medium is registered at 128k physical context, a 100k compaction threshold, and
228k provider session capacity; Devstral is registered at its full 256k physical
window with no pre-limit compaction and 456k provider capacity. Tasks admit context and cumulative budget through
`model_context_tokens` and `model_session_tokens`. The isolated Vibe
configuration uses the lower of the profile compaction threshold and the
task-admitted context, and the task contract caps cumulative use at 456k. This
is a lossy multi-epoch work budget, not a larger physical model window, so
workers must keep plans, decisions, and implementation state in durable files.

## Durable evidence

Store acknowledgements, baselines, results, and trajectories outside the
target. `execute` uses an isolated temporary `VIBE_HOME`, persists the full Vibe
trajectory at the requested path, and derives the result envelope from the
baseline diff. Do not load the full trajectory into controller context unless a
narrow failure diagnostic requires it. The baseline contains hashes, not backup
contents, so it detects changes but does not provide rollback.
Use bounded defaults: Medium planning about 200k cumulative tokens and 20
turns, Devstral coding up to its admitted 456k cumulative capacity and 20 turns,
and focused repair about 120k and 12 turns. Tasks are hard-capped at 456k
cumulative tokens, 24 turns, 12 context references, and 80,000 referenced source
characters. A profile-wide admission change requires an explicit human-controller
decision; otherwise reduce or correct the task shape after a token-limit failure.
Vibe's cumulative counter includes prompt and completion tokens across every
turn, including cached prompt tokens; it is not the same as the live context
window. The compact run envelope recovers these figures from Vibe session
metadata even when abnormal exit leaves stdout empty.
Read planning artifacts completely, inspect production diffs, spot-check
worker-authored tests, and rely on root-authored contracts for mechanical
coverage. Report realized usage when Vibe exposes it; preserve explicit nulls
instead of presenting session budgets as consumption or cost.

## Legacy exception

Use `model-execution-harness/graph-runtime/orchestrate.py` only when the task explicitly needs a
feature the default harness does not provide: graphs, managed runtime lifecycle,
transactional materialization, snapshots with rollback, or durable quarantine
management. Apply its own README and contracts when taking this exception.

## Common commands

Read [HARNESS-QUICK-START.md](HARNESS-QUICK-START.md) before operating an
initiative.

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py status initiatives\mc-mod-core --repo .
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py run initiatives\mc-mod-core --repo .
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py approve initiatives\mc-mod-core --task task-id --repo .
```
