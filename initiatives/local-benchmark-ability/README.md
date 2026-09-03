# Ollama model benchmarks

This initiative runs `lm-evaluation-harness` against models served by the local Ollama API.

The reusable runner is [`benchmark-ollama.ps1`](benchmark-ollama.ps1). Results and logged samples are written under [`results/`](results/).

## Smoke test

Run two examples from one model:

```powershell
Set-Location 'C:\Users\stevr\OneDrive\1 - Project\2026 AI-Learn\initiatives\local-benchmark-ability'
& .\benchmark-ollama.ps1 -Models 'ministral-3:3b' -SmokeTest
```

## Full run

Run the default cross-type evaluation for all configured Ollama models:

```powershell
Set-Location 'C:\Users\stevr\OneDrive\1 - Project\2026 AI-Learn\initiatives\local-benchmark-ability'
& .\benchmark-ollama.ps1
```

The default task set includes generation-compatible representatives for math
(`gsm8k`), broad knowledge (`mmlu_global_facts_generative`), reasoning
(`arc_challenge_chat`), and coding (`humaneval_instruct`, `mbpp_instruct`),
instruction following (`ifeval`), truthfulness and bias (`truthfulqa_gen`,
`bbq_generate`), reading comprehension (`drop`), structured output
(`jsonschema_bench_easy`), translation (`wmt14-en-fr`), and long-form/long-
context work (`scrolls_govreport`).

Use a different task or task set with `-Tasks`, for example
`-Tasks 'gsm8k,ifeval'`. Tasks can also be selected by their 1-based number, or mixed
with names, such as `-Tasks '1,6,12'`. Use `-ItemsToEvaluate 10` for a bounded test
run; the limit is applied to each selected task. Omit it for a full evaluation.

The default task order is:

1. `gsm8k`
2. `mmlu_global_facts_generative`
3. `arc_challenge_chat`
4. `humaneval_instruct`
5. `mbpp_instruct`
6. `ifeval`
7. `truthfulqa_gen`
8. `bbq_generate`
9. `drop`
10. `jsonschema_bench_easy`
11. `wmt14-en-fr`
12. `scrolls_govreport`

The continuous wrapper accepts multiple tasks and continuously advances the
least-complete model/task cells. It chooses a model using the lowest task
frontier, breaks ties using the model's average completed count, and then
chooses that model's least-complete task. `-MinimumSavesPerModelTurn` keeps the
selected model active for at least that many successful saves before another
model is considered. An exhausted or failed task is skipped for that model and
the remaining tasks continue.

Models can be selected by their 1-based number from the default list, or by name:

```powershell
# granite4.2:8b
& .\benchmark-ollama.ps1 -Models 1 -ItemsToEvaluate 10

# granite4.2:8b and gemma4:12b
& .\benchmark-ollama-continuous.ps1 -Models 1,3 -Tasks 'gsm8k' -ItemsPerSave 5 -MinimumSavesPerModelTurn 3

# tasks 1, 6, and 12
& .\benchmark-ollama.ps1 -Models 1 -Tasks '1,6,12' -ItemsToEvaluate 10
```

The default model order is:

1. `granite4.2:8b`
2. `ornith-1.5:9b`
3. `gemma4:12b`
4. `gemma4:e4b`
5. `ministral-3:3b`
6. `ministral-3:8b`

## Saved runs and resume

Run a fixed five-item save with `-StartItemIndex` and `-ItemsPerSave`:

```powershell
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -StartItemIndex 0 -ItemsPerSave 5
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -StartItemIndex 5 -ItemsPerSave 5
```

Use `-ResumeFromSamples -ItemsPerSave 5` to inspect existing sample logs and continue at the
first missing item. Save/resume mode supports one task at a time, so specify
the task explicitly:

```powershell
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -ResumeFromSamples -ItemsPerSave 5
```

For a result written after every individual example, use the convenience switch:

```powershell
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -SaveEveryItem
```

`-SaveEveryItem` is equivalent to `-ResumeFromSamples -ItemsPerSave 1`: it resumes automatically and writes a timestamped result/sample file after each completed item. Because the current wrapper starts one `lm_eval` process per item, the model may be loaded again for each item and the run will be substantially slower.

To keep invoking the resumable runner continuously, use the outer wrapper and stop it with Ctrl+C:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k'
```

The wrapper has no per-task maximum: it runs until interrupted or until every
model/task cell is exhausted. It resumes from existing sample logs, using the
unique completed `doc_id` count as progress. `-ItemsPerSave` controls how many
items each child invocation evaluates and saves, and defaults to 1. Set
`-MinimumSavesPerModelTurn` to allow model reuse between process invocations:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 1,2,3,4,5,6 -Tasks '1,6,12' -ItemsPerSave 5 -MinimumSavesPerModelTurn 3
```

The minimum is a lower bound on successful saves, not a maximum. Once the
minimum has been reached, the next model turn is selected from the globally
least-advanced model/task cells. Within a model turn, the least-complete task
is selected after every save, so already advanced tasks are skipped.

`-DelayBetweenChunksSeconds` optionally pauses between saves. A child
evaluation failure marks that model/task cell exhausted and the scheduler
continues with the remaining cells.

Resume mode uses the logged `doc_id` values, continues from the first missing item rather than skipping gaps, and writes each run's timestamped results alongside earlier runs. Save/resume mode currently supports one task at a time. The per-save accuracy values are not a full-benchmark score until the samples are combined.

## Parameter compatibility aliases

Historical parameter names remain accepted as aliases. New commands should use
the clearer names below:

| Historical name | Preferred name |
| --- | --- |
| `Limit` | `ItemsToEvaluate` |
| `StartIndex` | `StartItemIndex` |
| `ChunkSize` | `ItemsPerSave` |
| `SavesPerModelTurn` | `MinimumSavesPerModelTurn` |
| `Resume` | `ResumeFromSamples` |
| `OneExample` | `SaveEveryItem` |
| `DelaySeconds` | `DelayBetweenChunksSeconds` |

The runner uses the installed editable checkout at `C:\git\lm-evaluation-harness` and the shared Python environment at `$env:USERPROFILE\.venvs\all\Scripts\python.exe` by default. Override either with `-HarnessPath` or `-PythonExe`.
