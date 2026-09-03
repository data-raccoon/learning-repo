# Local Model Benchmark

This initiative measures warm, single-user Ollama inference speed across the
locally installed models. It intentionally does not score answer quality;
coding and reasoning evaluations can reuse its configuration and result format
later.

## What is controlled

- every configured model receives the same versioned system message;
- the runner calls Ollama's local `/api/chat` endpoint directly, rather than
  Continue, so editor-specific prompts do not affect results;
- requests are serial and use `think: false`, `temperature: 0`, a fixed
  context window, fixed output caps, and `keep_alive: 30m`;
- each model has one unscored warm-up, then every scenario runs five times;
- cold-load time is retained in raw evidence and shown in a separate warm-up aggregate.

The default configuration is a snapshot of the seven models installed on
2026-08-21. Update `config/benchmark.json` deliberately when the comparison
set changes; never mix different configuration hashes in a report.

## Run

From the repository root:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\local-benchmark-speed\scripts\run_speed.py
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\local-benchmark-speed\scripts\report.py initiatives\local-benchmark-speed\results\runs\<run-file>.jsonl
```

`run_speed.py` automatically runs `report.py` as its final operation across all
JSONL evidence in the runs directory and updates only `all-runs.md` and
`all-runs.report.json`. The reports aggregate scored samples and warm-ups
separately by model, scenario, and identical request settings. `report.py` also
accepts multiple JSONL inputs to create a combined report across runs. The JSONL
files remain the raw evidence sources.

Use `--runs 3` for a quick smoke run. A standard comparison uses the default
five scored repetitions. The runner fails before work begins when any configured
model is unavailable.

## Metrics

- **TTFT (ms):** client-side time from request start until the first visible
  response content chunk.
- **Prompt eval tok/s:** Ollama's `prompt_eval_count / prompt_eval_duration`.
- **Generation tok/s:** Ollama's `eval_count / eval_duration`.
- **Wall time (ms):** client-side request start through final streamed response.

The report presents the median and p95 of each metric. Raw JSONL also stores
Ollama durations, response token counts, system-prompt and resolved-prompt
hashes, model digest, options, and host metadata for reproducibility.

## Interpretation

Compare only results produced on the same host and benchmark configuration.
Run no other GPU-heavy workload. The results reflect normal visible-response
speed, not hidden reasoning time, because `think` is disabled consistently.
