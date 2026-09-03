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
`-Tasks 'gsm8k,ifeval'`. Use `-Limit 10` for a bounded test run; the limit is
applied to each selected task. Omit it for a full evaluation.

The continuous wrapper accepts multiple tasks and switches to the next task
after each completed chunk. With multiple tasks, `-TotalItems` is the target
number of items per task per model. Use `-ContinueIndefinitely` with
`-ItemsPerModel` to continue until Ctrl+C or until a task is exhausted; an
exhausted or failed task is skipped for that model and the remaining tasks
continue.

Models can be selected by their 1-based number from the default list, or by name:

```powershell
# granite4.2:8b
& .\benchmark-ollama.ps1 -Models 1 -Limit 10

# granite4.2:8b and gemma4:12b
& .\benchmark-ollama-continuous.ps1 -Models 1,3 -Tasks 'gsm8k' -ChunkSize 5
```

The default model order is: 1 `granite4.2:8b`, 2 `ornith-1.5:9b`, 3 `gemma4:12b`, 4 `gemma4:e4b`, 5 `ministral-3:3b`, 6 `ministral-3:8b`.

## Chunked runs and resume

Run a fixed five-item chunk with `-StartIndex` and `-ChunkSize`:

```powershell
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -StartIndex 0 -ChunkSize 5
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -StartIndex 5 -ChunkSize 5
```

Use `-Resume -ChunkSize 5` to inspect existing sample logs and continue at the
first missing item. Chunk/resume mode supports one task at a time, so specify
the task explicitly:

```powershell
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -Resume -ChunkSize 5
```

For a result written after every individual example, use the convenience switch:

```powershell
& .\benchmark-ollama.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -OneExample
```

`-OneExample` is equivalent to `-Resume -ChunkSize 1`: it resumes automatically and writes a timestamped result/sample file after each completed item. Because the current wrapper starts one `lm_eval` process per item, the model may be loaded again for each item and the run will be substantially slower.

To keep invoking the resumable runner continuously, use the outer wrapper and stop it with Ctrl+C:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k'
```

Without `-ItemsPerModel`, the wrapper completes all `TotalItems` for the
first model across all selected tasks before switching to the next model,
using existing sample logs to resume. With `-ItemsPerModel`, it cycles through
the model list repeatedly. Single-task GSM8K defaults to 1,319 items; specify
`-TotalItems` for other tasks or task sets. `-ChunkSize` controls how many
items each child invocation evaluates and defaults to 1:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 'granite4.2:8b' -Tasks 'gsm8k' -ChunkSize 5
```

For a cross-type continuous run using the default task suite, provide an
explicit per-task target:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 'granite4.2:8b' -TotalItems 25 -ChunkSize 5
```

To reach 50 items per task, then continue in five-item chunks indefinitely:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 'ministral-3:3b' -TargetItemsPerModel 50 -ItemsPerModel 5 -ChunkSize 5 -ContinueIndefinitely
```

Advance each model by a fixed number of additional items before switching to the next model with `-ItemsPerModel`:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 1,2,3,4,5,6 -Tasks 'gsm8k' -ChunkSize 5 -ItemsPerModel 25
```

This saves after each five-item chunk. With `-ItemsPerModel`, the wrapper advances each model by up to that many items, returns to the first model after every model has run once, and continues cycling until all models reach `TotalItems`. A model currently at item 7 processes items 7–31 with `-ItemsPerModel 25`, while a model with no prior samples processes items 0–24.

Use `-TargetItemsPerModel` for the original absolute-target behavior:

```powershell
& .\benchmark-ollama-continuous.ps1 -Models 1,2,3,4,5,6 -Tasks 'gsm8k' -ChunkSize 5 -TargetItemsPerModel 25
```

This processes each model through item 24 and then stops. The options can be combined: the wrapper first reaches `-TargetItemsPerModel`, then continues cycling with `-ItemsPerModel`. For example, `-TargetItemsPerModel 25 -ItemsPerModel 10` processes each model through item 24 on its first pass, then continues in 10-item advances until `TotalItems`.

Set `-ItemsPerModel 0` and `-TargetItemsPerModel 0` (both defaults) to process the full `TotalItems` for every model in one sequential pass.

Optional `-DelaySeconds` pauses between chunks; `-MaxIterations` provides a finite test limit. The continuous wrapper currently stops on an evaluation error rather than silently retrying it.

Resume mode uses the logged `doc_id` values, continues from the first missing item rather than skipping gaps, and writes each run's timestamped results alongside earlier runs. Chunk/resume mode currently supports one task at a time. The per-chunk accuracy values are not a full-benchmark score until the samples are combined.

The runner uses the installed editable checkout at `C:\git\lm-evaluation-harness` and the shared Python environment at `$env:USERPROFILE\.venvs\all\Scripts\python.exe` by default. Override either with `-HarnessPath` or `-PythonExe`.
