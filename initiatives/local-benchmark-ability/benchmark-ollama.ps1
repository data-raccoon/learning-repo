param(
    [string]$HarnessPath = 'C:\git\lm-evaluation-harness',
    [string]$PythonExe = "$env:USERPROFILE\.venvs\all\Scripts\python.exe",
    [string[]]$Models = @(
        'granite4.2:8b',
        'ornith-1.5:9b',
        'gemma4:12b',
        'gemma4:e4b',
        'ministral-3:3b',
        'ministral-3:8b'
    ),
    # Generation-compatible representatives for the main benchmark types.
    # The local-chat-completions backend cannot run ordinary loglikelihood or
    # multiple-choice tasks, so use generative variants where available.
    [string]$Tasks = 'gsm8k,mmlu_global_facts_generative,arc_challenge_chat,humaneval_instruct,mbpp_instruct,ifeval,truthfulqa_gen,bbq_generate,drop,jsonschema_bench_easy,wmt14-en-fr,scrolls_govreport',
    [Alias('Limit')]
    [int]$ItemsToEvaluate = 0,
    [Alias('StartIndex')]
    [int]$StartItemIndex = 0,
    [Alias('ChunkSize')]
    [int]$ItemsPerSave = 0,
    [Alias('Resume')]
    [switch]$ResumeFromSamples,
    [Alias('OneExample')]
    [switch]$SaveEveryItem,
    [int]$MaxGenToks = 2048,
    [int]$RequestTimeoutSeconds = 1200,
    [switch]$SmokeTest,
    [switch]$Offline
)

$ErrorActionPreference = 'Stop'

$initiativeRoot = $PSScriptRoot
. (Join-Path $initiativeRoot 'benchmark-common.ps1')
$taskOverridesPath = Join-Path $initiativeRoot 'task-overrides'
$evaluationSettings = Get-Content -Raw -LiteralPath (Join-Path $initiativeRoot 'evaluation-settings.json') | ConvertFrom-Json
$generationArguments = ($evaluationSettings.generation_kwargs.PSObject.Properties | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join ','
$generationArguments = "$generationArguments,max_gen_toks=$MaxGenToks"
$ollamaContextSize = [int]$evaluationSettings.ollama_context_size
if ($RequestTimeoutSeconds -lt 1) {
    throw 'RequestTimeoutSeconds must be greater than zero.'
}
$seedArguments = $evaluationSettings.seeds -join ','
$tokenizedRequests = ([string]$evaluationSettings.tokenized_requests).ToLowerInvariant()
$availableModels = @(
    'granite4.2:8b',
    'ornith-1.5:9b',
    'gemma4:12b',
    'gemma4:e4b',
    'ministral-3:3b',
    'ministral-3:8b'
)
$availableTasks = @(
    'gsm8k',
    'mmlu_global_facts_generative',
    'arc_challenge_chat',
    'humaneval_instruct',
    'mbpp_instruct',
    'ifeval',
    'truthfulqa_gen',
    'bbq_generate',
    'drop',
    'jsonschema_bench_easy',
    'wmt14-en-fr',
    'scrolls_govreport'
)

$resolvedModels = foreach ($modelSelector in $Models) {
    $selectorText = ([string]$modelSelector).Trim()
    $selectorNumber = 0
    if ([int]::TryParse($selectorText, [ref]$selectorNumber)) {
        if ($selectorNumber -lt 1 -or $selectorNumber -gt $availableModels.Count) {
            throw "Model number $selectorNumber is invalid. Choose a number from 1 to $($availableModels.Count)."
        }

        $availableModels[$selectorNumber - 1]
    }
    elseif ($selectorText) {
        $selectorText
    }
}
$Models = @($resolvedModels)

if (-not (Test-Path -LiteralPath $HarnessPath -PathType Container)) {
    throw "Harness directory not found: $HarnessPath"
}

if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw "Python executable not found: $PythonExe"
}

if (-not (Test-Path -LiteralPath $taskOverridesPath -PathType Container)) {
    throw "Task override directory not found: $taskOverridesPath"
}

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'The ollama command is not available on PATH.'
}

if ($SaveEveryItem) {
    if ($ItemsToEvaluate -gt 0 -or $StartItemIndex -gt 0 -or ($ItemsPerSave -gt 0 -and $ItemsPerSave -ne 1)) {
        throw 'SaveEveryItem cannot be combined with ItemsToEvaluate, StartItemIndex, or ItemsPerSave other than 1.'
    }

    $ResumeFromSamples = $true
    $ItemsPerSave = 1
}

if ($ItemsToEvaluate -lt 0 -or $StartItemIndex -lt 0 -or $ItemsPerSave -lt 0) {
    throw 'ItemsToEvaluate, StartItemIndex, and ItemsPerSave must be zero or greater.'
}

if ($ItemsToEvaluate -gt 0 -and ($StartItemIndex -gt 0 -or $ItemsPerSave -gt 0 -or $ResumeFromSamples)) {
    throw 'Use either ItemsToEvaluate or save/resume mode, not both.'
}

if ($ResumeFromSamples -and $StartItemIndex -gt 0) {
    throw 'ResumeFromSamples determines StartItemIndex automatically; omit StartItemIndex when using ResumeFromSamples.'
}

$taskNames = foreach ($taskSelector in ($Tasks -split ',')) {
    $selectorText = $taskSelector.Trim()
    $selectorNumber = 0
    if ([int]::TryParse($selectorText, [ref]$selectorNumber)) {
        if ($selectorNumber -lt 1 -or $selectorNumber -gt $availableTasks.Count) {
            throw "Task number $selectorNumber is invalid. Choose a number from 1 to $($availableTasks.Count)."
        }

        $availableTasks[$selectorNumber - 1]
    }
    elseif ($selectorText) {
        $selectorText
    }
}
$taskNames = @($taskNames)
if ($taskNames.Count -eq 0) {
    throw 'Tasks must contain at least one task name.'
}
$Tasks = $taskNames -join ','

$codeEvalTasks = @('humaneval_instruct', 'mbpp_instruct')
$selectedCodeEvalTasks = @($taskNames | Where-Object { $codeEvalTasks -contains $_ })
if ($selectedCodeEvalTasks.Count -gt 0 -and $env:OS -eq 'Windows_NT') {
    throw "Tasks [$($selectedCodeEvalTasks -join ', ')] execute generated Python and are not supported by the Windows code-eval metric. Use initiatives/local-benchmark-ability/code-eval-sandbox-v2 for per-candidate Linux isolation."
}

if (($ResumeFromSamples -or $ItemsPerSave -gt 0 -or $StartItemIndex -gt 0) -and $taskNames.Count -ne 1) {
    throw 'Save and resume mode currently require exactly one task in -Tasks.'
}

function Get-CompletedSampleIds {
    param(
        [Parameter(Mandatory = $true)]
        [string]$OutputPath,
        [Parameter(Mandatory = $true)]
        [string]$TaskName
    )

    $completedIds = [System.Collections.Generic.HashSet[int]]::new()
    if (-not (Test-Path -LiteralPath $OutputPath -PathType Container)) {
        return @()
    }

    $sampleFiles = Get-ChildItem -LiteralPath $OutputPath -Recurse -File -Filter "samples_${TaskName}_*.jsonl" -ErrorAction SilentlyContinue
    foreach ($sampleFile in $sampleFiles) {
        foreach ($line in (Get-Content -LiteralPath $sampleFile.FullName)) {
            if ([string]::IsNullOrWhiteSpace($line)) {
                continue
            }

            try {
                $sample = $line | ConvertFrom-Json -ErrorAction Stop
                $rawResponse = [string]$sample.resps[0][0]
                if ($null -ne $sample.doc_id -and -not [string]::IsNullOrWhiteSpace($rawResponse)) {
                    $completedIds.Add([int]$sample.doc_id) | Out-Null
                }
            }
            catch {
                Write-Warning "Ignoring malformed sample record in $($sampleFile.Name)."
            }
        }
    }

    return @($completedIds | ForEach-Object { [int]$_ })
}

function New-SampleArguments {
    param(
        [Parameter(Mandatory = $true)]
        [object[]]$BaseArguments,
        [Parameter(Mandatory = $true)]
        [string]$TaskName,
        [Parameter(Mandatory = $true)]
        [int]$StartIndex,
        [Parameter(Mandatory = $true)]
        [int]$ChunkSize
    )

    $sampleIndices = @($StartIndex..($StartIndex + $ChunkSize - 1))
    $sampleSpecObject = @{}
    $sampleSpecObject[$TaskName] = $sampleIndices
    $sampleSpec = $sampleSpecObject | ConvertTo-Json -Compress
    # Windows PowerShell strips embedded JSON quotes when passing an
    # argument to a native executable. Escape them for Python's argv
    # parser so lm_eval receives valid JSON.
    $sampleSpecForNative = $sampleSpec -replace '"', '\"'

    return @($BaseArguments + @('--samples', $sampleSpecForNative))
}

$resultsRoot = Get-BenchmarkResultsRoot -Root $initiativeRoot -HarnessPath $HarnessPath -PythonExe $PythonExe -MaxGenToks $MaxGenToks
Write-Host "Configuration results: $resultsRoot"
$env:OPENAI_API_KEY = 'ollama'

if ($SmokeTest -and $ItemsToEvaluate -eq 0) {
    $ItemsToEvaluate = 2
}

if ($SmokeTest -and ($ResumeFromSamples -or $ItemsPerSave -gt 0 -or $StartItemIndex -gt 0)) {
    throw 'SmokeTest cannot be combined with save or resume mode.'
}

$previousPythonIoEncoding = $env:PYTHONIOENCODING
$previousHfDatasetsOffline = $env:HF_DATASETS_OFFLINE
$previousHfHubOffline = $env:HF_HUB_OFFLINE
$previousTqdmAscii = $env:TQDM_ASCII
$previousOutputEncoding = $OutputEncoding
$previousConsoleOutputEncoding = [Console]::OutputEncoding
Push-Location $HarnessPath
try {
    $env:PYTHONIOENCODING = 'utf-8'
    # Windows PowerShell 5.1 decodes native stdout with the console code page.
    # If that page is OEM 850, UTF-8 table glyphs such as ↑ and ± become
    # mojibake (for example, "Ôåæ" and "┬▒"). Keep the captured
    # lm_eval output in UTF-8 for both native-process decoding and rendering.
    $utf8Encoding = [System.Text.UTF8Encoding]::new($false)
    $OutputEncoding = $utf8Encoding
    [Console]::OutputEncoding = $utf8Encoding
    # Windows PowerShell can render tqdm's Unicode bar glyphs as mojibake.
    # Keep the final lm_eval summary in UTF-8, but use a valid two-character
    # ASCII progress bar charset (space for empty, # for full).
    $env:TQDM_ASCII = ' #'
    if ($Offline) {
        $env:HF_DATASETS_OFFLINE = '1'
        $env:HF_HUB_OFFLINE = '1'
        Write-Host 'Hugging Face offline mode enabled; using local dataset caches only.'
    }

    foreach ($sourceModel in $Models) {
        $model = Ensure-BenchmarkContextModel -Model $sourceModel -ContextSize $ollamaContextSize
        $outputPath = Get-BenchmarkModelPath -ResultsRoot $resultsRoot -Model $model
        # Apply the shared generation policy through CLI gen_kwargs so every
        # selected task uses the same explicit budget and no hidden reasoning.
        $modelArgs = "model=$model,base_url=http://127.0.0.1:11434/v1/chat/completions,tokenized_requests=$tokenizedRequests,num_concurrent=1,max_retries=3,timeout=$requestTimeoutSeconds,max_gen_toks=$MaxGenToks"

        $chunkMode = $ResumeFromSamples -or $ItemsPerSave -gt 0 -or $StartItemIndex -gt 0
        $effectiveStartIndex = $StartItemIndex
        $effectiveChunkSize = $ItemsPerSave
        if ($chunkMode -and $effectiveChunkSize -eq 0) {
            $effectiveChunkSize = 5
        }

        if ($ResumeFromSamples) {
            $completedIds = Get-CompletedSampleIds -OutputPath $outputPath -TaskName $taskNames[0]
            $completedSet = [System.Collections.Generic.HashSet[int]]::new()
            foreach ($completedId in $completedIds) {
                $completedSet.Add($completedId) | Out-Null
            }

            $effectiveStartIndex = 0
            while ($completedSet.Contains($effectiveStartIndex)) {
                $effectiveStartIndex++
            }

            Write-Host "Resuming $model at $($taskNames[0]) item $effectiveStartIndex"
        }

        $arguments = @(
            '-m', 'lm_eval', 'run',
            '--model', $evaluationSettings.backend,
            '--model_args', $modelArgs,
            '--tasks', $Tasks,
            '--include_path', $taskOverridesPath,
            '--batch_size', '1',
            '--gen_kwargs', $generationArguments,
            '--seed', $seedArguments,
            '--output_path', $outputPath,
            '--log_samples'
        )
        if ($evaluationSettings.apply_chat_template) {
            $arguments += '--apply_chat_template'
        }
        $arguments += @('--fewshot_as_multiturn', ([string]$evaluationSettings.fewshot_as_multiturn).ToLowerInvariant())

        $baseArguments = @($arguments)

        if ($chunkMode) {
            $arguments = @(New-SampleArguments -BaseArguments $baseArguments -TaskName $taskNames[0] -StartIndex $effectiveStartIndex -ChunkSize $effectiveChunkSize)
            Write-Host "Evaluating $model on $Tasks, items $effectiveStartIndex-$($effectiveStartIndex + $effectiveChunkSize - 1)"
        }
        elseif ($ItemsToEvaluate -gt 0) {
            $arguments += @('--limit', $ItemsToEvaluate.ToString())
            Write-Host "Evaluating $model on $Tasks, first $ItemsToEvaluate items"
        }
        else {
            Write-Host "Evaluating $model on $Tasks"
        }

        $taskCompleted = $false
        $previousErrorActionPreference = $ErrorActionPreference
        try {
            # lm_eval writes normal progress and warning messages to stderr.
            # Capture them without turning them into terminating PowerShell
            # errors; the Python process exit code is authoritative.
            $ErrorActionPreference = 'Continue'
            $evaluationOutput = @(& $PythonExe @arguments 2>&1)
            $evaluationExitCode = $LASTEXITCODE
        }
        finally {
            $ErrorActionPreference = $previousErrorActionPreference
        }

        if ($chunkMode -and $evaluationExitCode -ne 0) {
            $evaluationText = $evaluationOutput | Out-String
            $sampleRangeMatch = [regex]::Match($evaluationText, 'Elements of --samples[\s\S]*?k=(\d+)')
            if ($sampleRangeMatch.Success) {
                $datasetSize = [int]$sampleRangeMatch.Groups[1].Value

                if ($effectiveStartIndex -ge $datasetSize) {
                    $taskCompleted = $true
                    $evaluationOutput = @()
                    $evaluationExitCode = 0
                    Write-Host "No work remains for $model on $($taskNames[0]); the task has $datasetSize items."
                }
                elseif ($effectiveStartIndex + $effectiveChunkSize -gt $datasetSize) {
                    $effectiveChunkSize = $datasetSize - $effectiveStartIndex
                    $arguments = @(New-SampleArguments -BaseArguments $baseArguments -TaskName $taskNames[0] -StartIndex $effectiveStartIndex -ChunkSize $effectiveChunkSize)
                    Write-Host "Retrying $model on $Tasks with final partial chunk, items $effectiveStartIndex-$($datasetSize - 1)"
                    $previousErrorActionPreference = $ErrorActionPreference
                    try {
                        $ErrorActionPreference = 'Continue'
                        $evaluationOutput = @(& $PythonExe @arguments 2>&1)
                        $evaluationExitCode = $LASTEXITCODE
                    }
                    finally {
                        $ErrorActionPreference = $previousErrorActionPreference
                    }
                    if ($evaluationExitCode -eq 0) {
                        $taskCompleted = $true
                    }
                }
            }
        }

        $evaluationOutput | ForEach-Object { Write-Host ([string]$_) }
        if ($evaluationExitCode -ne 0) {
            throw "Evaluation failed for $model with exit code $evaluationExitCode"
        }

        if ($taskCompleted) {
            # The continuous wrapper uses this marker to advance without
            # launching another out-of-range chunk.
            $global:LASTEXITCODE = 0
            Write-Output "__BENCHMARK_TASK_COMPLETE__ task=$($taskNames[0]) model=$model"
        }
    }
}
finally {
    Pop-Location
    $env:PYTHONIOENCODING = $previousPythonIoEncoding
    if ($null -eq $previousHfDatasetsOffline) {
        Remove-Item Env:HF_DATASETS_OFFLINE -ErrorAction SilentlyContinue
    }
    else {
        $env:HF_DATASETS_OFFLINE = $previousHfDatasetsOffline
    }
    if ($null -eq $previousHfHubOffline) {
        Remove-Item Env:HF_HUB_OFFLINE -ErrorAction SilentlyContinue
    }
    else {
        $env:HF_HUB_OFFLINE = $previousHfHubOffline
    }
    if ($null -eq $previousTqdmAscii) {
        Remove-Item Env:TQDM_ASCII -ErrorAction SilentlyContinue
    }
    else {
        $env:TQDM_ASCII = $previousTqdmAscii
    }
    $OutputEncoding = $previousOutputEncoding
    [Console]::OutputEncoding = $previousConsoleOutputEncoding
}

Write-Host "Results saved under $resultsRoot"
