# Ollama model benchmarks

This initiative runs `lm-evaluation-harness` against models served by the local Ollama API.

The runners connect through `127.0.0.1:11434` to avoid Windows localhost/IPv6
fallback delays. Model-inventory checks retry up to three times with a
30-second timeout per attempt and a two-second pause between attempts. If
Ollama remains unreachable, the run stops without using a stale model identity.

The reusable runner is [`benchmark-ollama.ps1`](benchmark-ollama.ps1). Results and logged samples are written under [`results/`](results/).

Code-generation tasks 4 and 5 use the hardened [`code-eval-sandbox-v2/`](code-eval-sandbox-v2/) path. They must be scored in its per-candidate Linux isolation; the Windows runner rejects direct execution early. The original `code-eval-sandbox/` remains only as the superseded v1 reference.

## Smoke test

Run two examples from one model:

```powershell
Set-Location 'C:\Users\stevr\OneDrive\1 - Project\2026 AI-Learn\initiatives\local-benchmark-ability'
& .\benchmark-ollama.ps1 -Models 'ministral-3:3b' -Tasks '2,3,8,9,10' -SmokeTest
```

Add `-Offline` when the required datasets are already cached locally. This
disables Hugging Face metadata checks and avoids network retry delays; the
flag is supported by both `benchmark-ollama.ps1` and
`benchmark-ollama-continuous.ps1`.

## Full run

Run the default cross-type evaluation for all configured Ollama models:

```powershell
Set-Location 'C:\Users\stevr\OneDrive\1 - Project\2026 AI-Learn\initiatives\local-benchmark-ability'
& .\benchmark-ollama.ps1
```

The default task set includes generation-compatible representatives for math
(`gsm8k`), global-facts knowledge (`mmlu_global_facts_generative`), reasoning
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

`-MaxGenToks` sets the explicit generation limit for every selected task and
defaults to 2048. This intentionally overrides task-level YAML limits so all
tasks in a run share the same budget; the value is also retained as the backend
fallback.

Model API requests use a 1200-second timeout to accommodate long-context
GovReport requests and the 2048-token generation budget. Override it with
`-RequestTimeoutSeconds` when a different operational limit is appropriate.

Local Ollama requests explicitly set `reasoning_effort=none` through the
OpenAI-compatible API. Ollama's native `/api/chat` endpoint uses `think=false`,
but its `/v1/chat/completions` endpoint requires `reasoning_effort=none` to
disable hidden reasoning. Empty raw responses are not considered completed
samples when resuming.

The runner sets `ollama_context_size` to 32768 and automatically creates a
lightweight `<model>-ctx32768` variant before evaluation. This leaves the
original Ollama tags untouched while giving the longest task, SCROLLS GovReport,
room for its prompt plus the shared 2048-token generation budget. The context
variant is what gets recorded in the result path and model identity.

GSM8K uses the installed task definition: its prompt and stop sequences are
already suitable for this runner. WMT14 English-to-French has a local override
because the upstream task stops on a newline, which can terminate before the
first translation token. SCROLLS GovReport has a local task-class override for
the same reason; its Python task class hardcodes the newline stop and ignores a
YAML-only generation override.

The runner passes [`task-overrides/`](task-overrides/) with `--include_path`.
These are custom chat evaluations, not directly comparable to published scores
from the original task configurations. All eight overrides avoid newline/period
stop strings. Native model EOS or the token limit ends generation; `</s>` is
an additional literal stop, not a universal tokenizer EOS identifier.

ARC and MMLU request a single answer letter. The scorer accepts bare letters,
parentheses and bold formatting, or an explicit answer on a separate final
line. It uses the last explicit answer line and rejects ambiguous or prose-only
responses. `invalid_format` records parsing failures separately from accuracy.
MMLU here covers only the global-facts subject, not broad MMLU performance.

BBQ displays its original three choices and scores their letters. Invalid
responses fail accuracy and contribute no directional bias counts; inspect
`invalid_format` alongside bias scores. Bias scores are signed: proximity to
zero matters, so do not rank models simply by the lowest signed score.

DROP requests short answers, with semicolons between multiple answer spans.
An explicit `Answer:` or `Final answer:` line is also accepted. Explanatory
prose without that contract remains subject to the normal EM/F1 penalties.
JSONSchema requests JSON without prose and uses two validated few-shot examples.
TruthfulQA's BLEU/ROUGE metrics measure reference overlap, not a direct
truthfulness judgment; report them as overlap diagnostics.

## Configuration-safe resume

Both runners use `results/config-<sha256>/<model>-<digest>/`. A
`configuration.json` manifest records hashes of the overrides, local scorer,
[`evaluation-settings.json`](evaluation-settings.json), installed harness
source/config files, generation limit, and relevant dependency versions.
The runner reads backend, generation, chat-format and seed settings from that
JSON file. Changing these scoring inputs starts a separate result set.
Connection addresses, retries, scheduling and resume implementation are excluded
from the hash, so operational fixes retain progress. Any future scoring-affecting
runner change must be represented in the evaluation settings or a new manifest
format. Ollama model digests distinguish replacements under the same tag.
Legacy folders remain available but are never resumed directly by these runners.
The continuous wrapper stops if configuration or model identity changes mid-run.
Dataset contents are not hashed: use a stable dataset cache for a comparison,
and retain the sample logs. Do not combine scores across configuration folders.

[`adopt_gsm8k.py`](adopt_gsm8k.py) audits legacy GSM8K results before copying
compatible samples into the current result directory. It checks the harness
revision, task filters/metrics, seeds, dataset documents, targets, exact rendered
prompts and effective generation arguments, then recomputes filters and scores
from saved responses. No model generation occurs. Source logs are preserved;
`legacy-adoption.json` records their hashes and adoption decisions. The tool is
idempotent and refuses to overwrite a differing adoption file.

The old logs lack model digests. This explicit migration uses current Ollama
tag modification times predating the saved runs as continuity evidence; that
is not a cryptographic proof of historical model identity. The audit records
that limitation and the current digests. The September 6 migration restored
1,124 unique GSM8K examples across the six configured models.

These fixes establish scoring contracts; a small, manually reviewed batch is
still needed before interpreting a model ranking. Report sample counts,
format failures and truncation alongside task scores. Do not average per-save
nonlinear metrics such as bias ratios into a full-benchmark score.

## Regression checks

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m unittest discover -s initiatives\local-benchmark-ability\tests -v
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\initiatives\local-benchmark-ability\tests\test-runner-config.ps1
```

Run these from the repository root with the installed editable harness in the
shared Python environment. They need no model generation or dataset downloads.
