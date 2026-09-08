param(
    [string]$RunnerPath = (Join-Path $PSScriptRoot 'benchmark-ollama.ps1'),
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
    # Keep this aligned with the main runner's default cross-type suite.
    [string]$Tasks = 'gsm8k,mmlu_global_facts_generative,arc_challenge_chat,humaneval_instruct,mbpp_instruct,ifeval,truthfulqa_gen,bbq_generate,drop,jsonschema_bench_easy,wmt14-en-fr,scrolls_govreport',
    [Alias('ChunkSize')]
    [int]$ItemsPerSave = 1,
    [Alias('SavesPerModelTurn')]
    [int]$MinimumSavesPerModelTurn = 1,
    [int]$MaxGenToks = 2048,
    [Alias('DelaySeconds')]
    [int]$DelayBetweenChunksSeconds = 0,
    [switch]$Offline
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $RunnerPath -PathType Leaf)) {
    throw "Runner script not found: $RunnerPath"
}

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
if ($Models.Count -eq 0) {
    throw 'Models must contain at least one model name or number.'
}

if ($ItemsPerSave -lt 1 -or $MinimumSavesPerModelTurn -lt 1 -or $DelayBetweenChunksSeconds -lt 0) {
    throw 'ItemsPerSave and MinimumSavesPerModelTurn must be at least 1; DelayBetweenChunksSeconds must be zero or greater.'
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

$resolvedRunnerPath = (Resolve-Path -LiteralPath $RunnerPath).Path
$runnerRoot = Split-Path -Parent $resolvedRunnerPath
. (Join-Path $runnerRoot 'benchmark-common.ps1')
$evaluationSettings = Get-Content -Raw -LiteralPath (Join-Path $runnerRoot 'evaluation-settings.json') | ConvertFrom-Json
$ollamaContextSize = [int]$evaluationSettings.ollama_context_size
$resultsRoot = Get-BenchmarkResultsRoot -Root $runnerRoot -HarnessPath $HarnessPath -PythonExe $PythonExe -MaxGenToks $MaxGenToks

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

$runnerParameters = @{
    HarnessPath = $HarnessPath
    PythonExe = $PythonExe
    MaxGenToks = $MaxGenToks
    ResumeFromSamples = $true
    Offline = $Offline
}

$invocations = 0
$taskLabel = $taskNames -join ', '
Write-Host "Continuous mode started for tasks [$taskLabel] with ItemsPerSave=$ItemsPerSave and MinimumSavesPerModelTurn=$MinimumSavesPerModelTurn. The scheduler stays with each selected model for at least the configured number of successful saves. Press Ctrl+C to stop after the current child invocation."

$contextModels = @($Models | ForEach-Object {
    Ensure-BenchmarkContextModel -Model $_ -ContextSize $ollamaContextSize
})
$startupInventory = Get-BenchmarkInventory
$modelStates = @(foreach ($model in $contextModels) {
    $outputPath = Get-BenchmarkModelPath -ResultsRoot $resultsRoot -Model $model -Inventory $startupInventory
    $taskStates = @{}

    foreach ($taskName in $taskNames) {
        $completedSet = [System.Collections.Generic.HashSet[int]]::new()
        foreach ($completedId in (Get-CompletedSampleIds -OutputPath $outputPath -TaskName $taskName)) {
            $completedSet.Add($completedId) | Out-Null
        }

        $nextIndex = 0
        while ($completedSet.Contains($nextIndex)) {
            $nextIndex++
        }

        $taskStates[$taskName] = [pscustomobject]@{
            TaskName = $taskName
            CompletedSet = $completedSet
            NextIndex = $nextIndex
            Exhausted = $false
        }
    }

    [pscustomobject]@{
        Model = $model
        OutputPath = $outputPath
        TaskStates = $taskStates
        TaskCursor = 0
    }
})

function Select-ModelForTurn {
    param(
        [Parameter(Mandatory = $true)]
        [object[]]$States,
        [Parameter(Mandatory = $true)]
        [int]$StartIndex
    )

    $bestState = $null
    $bestMinimumDone = [double]::PositiveInfinity
    $bestAverageDone = [double]::PositiveInfinity

    for ($offset = 0; $offset -lt $States.Count; $offset++) {
        $modelIndex = ($StartIndex + $offset) % $States.Count
        $modelState = $States[$modelIndex]
        $activeDoneCounts = @()

        foreach ($taskName in $taskNames) {
            $taskState = $modelState.TaskStates[$taskName]
            if (-not $taskState.Exhausted) {
                $activeDoneCounts += [double]$taskState.CompletedSet.Count
            }
        }

        if ($activeDoneCounts.Count -eq 0) {
            continue
        }

        $minimumDone = ($activeDoneCounts | Measure-Object -Minimum).Minimum
        $averageDone = ($activeDoneCounts | Measure-Object -Average).Average
        $isBetter = $minimumDone -lt $bestMinimumDone -or (
            $minimumDone -eq $bestMinimumDone -and $averageDone -lt $bestAverageDone
        )

        if ($isBetter) {
            $bestState = $modelState
            $bestMinimumDone = $minimumDone
            $bestAverageDone = $averageDone
        }
    }

    return $bestState
}

function Select-TaskForModel {
    param(
        [Parameter(Mandatory = $true)]
        [object]$ModelState
    )

    $selectedTaskState = $null
    $selectedTaskIndex = -1
    $lowestDone = [int]::MaxValue

    for ($offset = 0; $offset -lt $taskNames.Count; $offset++) {
        $taskIndex = ($ModelState.TaskCursor + $offset) % $taskNames.Count
        $taskState = $ModelState.TaskStates[$taskNames[$taskIndex]]
        if ($taskState.Exhausted) {
            continue
        }

        $done = $taskState.CompletedSet.Count
        if ($done -lt $lowestDone) {
            $selectedTaskState = $taskState
            $selectedTaskIndex = $taskIndex
            $lowestDone = $done
        }
    }

    if ($selectedTaskIndex -ge 0) {
        $ModelState.TaskCursor = ($selectedTaskIndex + 1) % $taskNames.Count
    }

    return $selectedTaskState
}

$modelCursor = 0
$currentModelState = $null
$successfulSavesForCurrentModel = 0

while ($true) {
    if ($null -eq $currentModelState -or $successfulSavesForCurrentModel -ge $MinimumSavesPerModelTurn) {
        $currentModelState = Select-ModelForTurn -States $modelStates -StartIndex $modelCursor
        $successfulSavesForCurrentModel = 0

        if ($null -eq $currentModelState) {
            Write-Host 'This run has no remaining eligible model/task cells; no global task status was changed.'
            break
        }

        $selectedModelIndex = [Array]::IndexOf($modelStates, $currentModelState)
        $modelCursor = ($selectedModelIndex + 1) % $modelStates.Count
        Write-Host "Starting model turn for $($currentModelState.Model). Minimum successful saves: $MinimumSavesPerModelTurn."
    }

    $selectedTaskState = Select-TaskForModel -ModelState $currentModelState
    if ($null -eq $selectedTaskState) {
        $currentModelState = $null
        continue
    }

    $currentRoot = Get-BenchmarkResultsRoot -Root $runnerRoot -HarnessPath $HarnessPath -PythonExe $PythonExe -MaxGenToks $MaxGenToks
    $currentPath = Get-BenchmarkModelPath -ResultsRoot $currentRoot -Model $currentModelState.Model
    if ($currentPath -ne $currentModelState.OutputPath) {
        throw 'Benchmark configuration or model changed during continuous evaluation. Restart the wrapper.'
    }
    $taskName = $selectedTaskState.TaskName
    $nextIndex = $selectedTaskState.NextIndex
    $runnerParameters['ItemsPerSave'] = $ItemsPerSave
    $runnerParameters['Tasks'] = $taskName
    $runnerParameters['Models'] = @($currentModelState.Model)
    $invocations++

    Write-Host "Starting invocation $invocations for $($currentModelState.Model) on $taskName (items $nextIndex-$($nextIndex + $ItemsPerSave - 1))"
    $runnerOutput = @()
    $runnerSucceeded = $true
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        # lm_eval writes normal progress and warning messages to stderr. Keep
        # those messages capturable without treating them as child failure;
        # the child's actual process exit code is authoritative here.
        $ErrorActionPreference = 'Continue'
        & $resolvedRunnerPath @runnerParameters 2>&1 | ForEach-Object { $runnerOutput += $_ }
        $runnerSucceeded = $LASTEXITCODE -eq 0
    }
    catch {
        $runnerOutput += $_
        $runnerSucceeded = $false
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    $runnerOutput | ForEach-Object { Write-Host ([string]$_) }
    $taskCompleted = @($runnerOutput | Where-Object { ([string]$_) -like '__BENCHMARK_TASK_COMPLETE__*' }).Count -gt 0

    if (-not $runnerSucceeded) {
        Write-Warning "Invocation $invocations failed for $($currentModelState.Model) on task '$taskName'; marking only this model/task cell exhausted for this run and continuing."
        $selectedTaskState.Exhausted = $true
        continue
    }

    $refreshedIds = Get-CompletedSampleIds -OutputPath $currentModelState.OutputPath -TaskName $taskName
    $previousDone = $selectedTaskState.CompletedSet.Count
    $selectedTaskState.CompletedSet.Clear()
    foreach ($completedId in $refreshedIds) {
        $selectedTaskState.CompletedSet.Add($completedId) | Out-Null
    }

    $nextIndex = 0
    while ($selectedTaskState.CompletedSet.Contains($nextIndex)) {
        $nextIndex++
    }
    $selectedTaskState.NextIndex = $nextIndex

    if ($taskCompleted) {
        if ($selectedTaskState.CompletedSet.Count -gt $previousDone) {
            $successfulSavesForCurrentModel++
        }
        $selectedTaskState.Exhausted = $true
        Write-Host "Completed $($currentModelState.Model) on $taskName; marking this model/task cell complete for this run and advancing to the next task/model."
        continue
    }

    if ($selectedTaskState.CompletedSet.Count -le $previousDone) {
        Write-Warning "Invocation $invocations produced no new samples for $($currentModelState.Model) on task '$taskName'; marking only this model/task cell exhausted for this run."
        $selectedTaskState.Exhausted = $true
        continue
    }

    $successfulSavesForCurrentModel++
    if ($DelayBetweenChunksSeconds -gt 0) {
        Start-Sleep -Seconds $DelayBetweenChunksSeconds
    }
}
