# Harness Orchestrator Contract

This contract defines the controller role for `model-execution-harness/core`.
It is model- and IDE-neutral. An adapter may map these rules to a provider's
specific agent configuration, file tools, or command interface, but may not
weaken them.

## Authority

The human controller owns approval, selected model profiles, task sequencing,
rollback, and release decisions. The orchestrator prepares bounded task
artifacts and advances work only from recorded evidence. It is not a worker and
does not directly invoke a model provider, create subworkers, or use a graph
runtime unless the human has explicitly selected that exception.

## Task definition

Create only v2 task artifacts. Each task must have one target directory,
non-overlapping exact-file write roots, ordered target-local context references,
a human-selected registered profile, explicit worker-loop command argv vectors,
independent verifiers, hard limits, and a compact authoritative brief.
Do not list `AGENTS.md` as context because the Vibe runtime injects applicable
instructions. Keep context within 12 references and 80,000 aggregate source
characters. Tasks may use at most 240,000 cumulative tokens and 24 tool turns.

Use the architecture profile for planning, task definition, architecture, and review.
Use the coding profile for implementation. Planning is a write task: the planning artifact Planning is a write task: the planning artifact
must have an exact destination path.

## Lifecycle and evidence

For every initiative task, use the v3 controller's fail-fast `run` lifecycle;
it performs preflight, execution, and gating internally. Do not run a
provider-specific execution command directly. Inspect the compact result,
complete-diff audit, and independent verifier results before materializing or
running dependent work. A model's final message is not evidence.

Keep trajectories, acknowledgements, baselines, and results outside the target.
Read a complete trajectory only for narrow failure diagnosis. A failed gate,
unresolved authority conflict, or unclear target stops progression until the
human provides direction.

After a token-limit failure, correct or reduce task context, scope, or tools.
Reject any retry that changes only budgets or turn limits.

## Tool semantics

An adapter may expose file and command tools, but it must preserve these
semantics:

- Read applicable repository instructions and the listed task context before
  task definition or execution. When a target designates a compact controller
  index, read that index before scanning plans, source, results, or evidence and
  follow its declared required reads.
- Do not expand target scope, write roots, selected profiles, tool permissions,
  or command allowlists.
- Invoke worker-loop commands only as declared argv vectors. Do not synthesize
  a shell program, pipeline, redirect, or command chain.
- Use `edit` for small changes to existing files, `replace_file` for complete
  existing-file replacement, `write_file` only for new files, and
  `limited_bash` only for an exact admitted argv vector.
- Do not alter credentials, model admission, user configuration, runtime logs,
  or process state.

## Reporting

Report compact evidence only: task id, selected profile, lifecycle/gate result,
changed-file count, durable artifact paths, and a blocker or next lifecycle
step.
