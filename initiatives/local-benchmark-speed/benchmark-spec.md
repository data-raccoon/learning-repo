# Speed benchmark specification v1

## Objective

Compare warm Ollama chat performance for all configured local models under
repeatable, single-user conditions.

## Protocol

1. Query `/api/tags` and require all configured model tags to be present.
2. Record model digest and host metadata in a JSONL metadata record.
3. For each model, explicitly unload it, then send one unscored warm-up chat request with `keep_alive`.
4. Run each fixed scenario serially for five scored repetitions.
5. Stream responses. Measure TTFT when the first non-empty visible content
   arrives; retain Ollama's final timing counters and client wall time.
6. Report median and nearest-rank p95 per model/scenario/request-settings group.
   Report warm-up groups separately with the same metric columns.
7. Emit both human-readable Markdown and machine-readable JSON reports after
   the raw JSONL evidence is complete.

## Fixed request shape

Every scored request has the configured system message followed by exactly one
user message. The runner passes `think: false`, `stream: true`, and the fixed
generation options. The system prompt text and every resolved user prompt are
hashed into output evidence. We do not use `raw: true`: this evaluates normal
Ollama chat templating while still keeping the explicit system instruction
identical across models.

## Acceptance criteria

- No request is made until all configured models are available.
- A successful run has one metadata record, one unscored warm-up record per
  model, and `models × scenarios × runs` scored records.
- Every scored record includes a model digest, prompt hashes, options, client
  timings, and Ollama final timing counters.
- The report excludes warm-ups and labels incomplete model/scenario groups.
