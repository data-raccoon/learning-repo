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
    [Alias('TotalItems')]
    [int]$MaxItemsPerTaskPerModel = 0,
    [Alias('ChunkSize')]
    [int]$ItemsPerSave = 1,
    [Alias('ItemsPerModel')]
    [int]$AdditionalItemsPerTaskPerModel = 0,
    [Alias('TargetItemsPerModel')]
    [int]$InitialTargetItemsPerTaskPerModel = 0,
    [int]$MaxGenToks = 512,
    [Alias('DelaySeconds')]
    [int]$DelayBetweenChunksSeconds = 0,
    [Alias('MaxIterations')]
    [int]$MaxChunks = 0,
    [Alias('ContinueIndefinitely')]
    [switch]$RunUntilStopped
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

if ($ItemsPerSave -lt 1 -or $AdditionalItemsPerTaskPerModel -lt 0 -or $InitialTargetItemsPerTaskPerModel -lt 0 -or $DelayBetweenChunksSeconds -lt 0 -or $MaxChunks -lt 0) {
    throw 'ItemsPerSave must be at least 1; AdditionalItemsPerTaskPerModel, InitialTargetItemsPerTaskPerModel, DelayBetweenChunksSeconds, and MaxChunks must be zero or greater.'
}

if ($RunUntilStopped -and $AdditionalItemsPerTaskPerModel -eq 0) {
    throw 'RunUntilStopped requires AdditionalItemsPerTaskPerModel greater than zero.'
}

if ($RunUntilStopped -and $MaxItemsPerTaskPerModel -gt 0) {
    throw 'RunUntilStopped cannot be combined with MaxItemsPerTaskPerModel; omit MaxItemsPerTaskPerModel to run until Ctrl+C or task exhaustion.'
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

if ($MaxItemsPerTaskPerModel -lt 0) {
    throw 'MaxItemsPerTaskPerModel must be zero or greater.'
}

if (-not $RunUntilStopped -and $MaxItemsPerTaskPerModel -eq 0) {
    if ($taskNames.Count -eq 1 -and $taskNames[0] -eq 'gsm8k') {
        $MaxItemsPerTaskPerModel = 1319
    }
    else {
        throw 'Specify -MaxItemsPerTaskPerModel when using multiple tasks; it is the per-task target per model.'
    }
}

$resolvedRunnerPath = (Resolve-Path -LiteralPath $RunnerPath).Path
$resultsRoot = Join-Path (Split-Path -Parent $resolvedRunnerPath) 'results'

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
                if ($null -ne $sample.doc_id) {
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
}

$invocations = 0
$stopRequested = $false
$taskLabel = $taskNames -join ', '
$itemLimitDescription = if ($InitialTargetItemsPerTaskPerModel -gt 0 -and $AdditionalItemsPerTaskPerModel -gt 0) {
    "through target $InitialTargetItemsPerTaskPerModel, then continuously by up to $AdditionalItemsPerTaskPerModel additional items per task per model"
}
elseif ($InitialTargetItemsPerTaskPerModel -gt 0) {
    "through target $InitialTargetItemsPerTaskPerModel total items per task per model"
}
elseif ($AdditionalItemsPerTaskPerModel -gt 0) {
    if ($RunUntilStopped) {
        "continuously by up to $AdditionalItemsPerTaskPerModel additional items per task per model until Ctrl+C or task exhaustion"
    }
    else {
        "continuously by up to $AdditionalItemsPerTaskPerModel additional items per task per model"
    }
}
else {
    "all $MaxItemsPerTaskPerModel items per task per model"
}
Write-Host "Continuous mode started for tasks [$taskLabel] with ItemsPerSave=$ItemsPerSave and $itemLimitDescription. Tasks switch after each completed save. Press Ctrl+C to stop after the current child invocation."

$modelStates = foreach ($model in $Models) {
    $slug = $model -replace '[:/]', '-'
    $outputPath = Join-Path $resultsRoot $slug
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
}

$continuousMode = $AdditionalItemsPerTaskPerModel -gt 0
$moreWork = $true
while ($moreWork -and -not $stopRequested) {
    $moreWork = $false

    foreach ($modelState in $modelStates) {
        # Freeze each task's target for this model pass. This lets the wrapper
        # round-robin between tasks after every chunk without extending the
        # current pass when a chunk completes.
        $passTargets = @{}
        foreach ($taskName in $taskNames) {
            $taskState = $modelState.TaskStates[$taskName]
            $nextIndex = $taskState.NextIndex

            if ($InitialTargetItemsPerTaskPerModel -gt 0 -and $AdditionalItemsPerTaskPerModel -eq 0) {
                $taskTarget = [Math]::Min($InitialTargetItemsPerTaskPerModel, $MaxItemsPerTaskPerModel)
            }
            elseif ($AdditionalItemsPerTaskPerModel -gt 0) {
                if ($InitialTargetItemsPerTaskPerModel -gt 0 -and $nextIndex -lt $InitialTargetItemsPerTaskPerModel) {
                    if ($RunUntilStopped) {
                        $taskTarget = $InitialTargetItemsPerTaskPerModel
                    }
                    else {
                        $taskTarget = [Math]::Min($InitialTargetItemsPerTaskPerModel, $MaxItemsPerTaskPerModel)
                    }
                }
                else {
                    if ($RunUntilStopped) {
                        $taskTarget = $nextIndex + $AdditionalItemsPerTaskPerModel
                    }
                    else {
                        $taskTarget = [Math]::Min($nextIndex + $AdditionalItemsPerTaskPerModel, $MaxItemsPerTaskPerModel)
                    }
                }
            }
            else {
                $taskTarget = $MaxItemsPerTaskPerModel
            }

            $passTargets[$taskName] = $taskTarget
        }

        while (-not $stopRequested) {
            $selectedTaskState = $null
            $selectedTaskIndex = -1

            for ($offset = 0; $offset -lt $taskNames.Count; $offset++) {
                $taskIndex = ($modelState.TaskCursor + $offset) % $taskNames.Count
                $candidateTask = $taskNames[$taskIndex]
                $candidateState = $modelState.TaskStates[$candidateTask]
                if (-not $candidateState.Exhausted -and $candidateState.NextIndex -lt $passTargets[$candidateTask]) {
                    $selectedTaskState = $candidateState
                    $selectedTaskIndex = $taskIndex
                    break
                }
            }

            if ($null -eq $selectedTaskState) {
                break
            }

            $moreWork = $true
            $taskName = $selectedTaskState.TaskName
            $nextIndex = $selectedTaskState.NextIndex
            $taskTarget = $passTargets[$taskName]
            $modelState.TaskCursor = ($selectedTaskIndex + 1) % $taskNames.Count

            if ($MaxChunks -gt 0 -and $invocations -ge $MaxChunks) {
                $stopRequested = $true
                break
            }

            $invocations++
            $currentChunkSize = [Math]::Min($ItemsPerSave, $taskTarget - $nextIndex)
            $runnerParameters['ItemsPerSave'] = $currentChunkSize
            $runnerParameters['Tasks'] = $taskName
            Write-Host "Starting invocation $invocations for $($modelState.Model) on $taskName (items $nextIndex-$($nextIndex + $currentChunkSize - 1))"
            $runnerParameters['Models'] = @($modelState.Model)

            & $resolvedRunnerPath @runnerParameters
            if (-not $?) {
                if ($RunUntilStopped) {
                    Write-Warning "Chunk invocation $invocations failed for $($modelState.Model) on task '$taskName'; marking this task exhausted for this model and continuing."
                    $selectedTaskState.Exhausted = $true
                    continue
                }
                throw "Chunk invocation $invocations failed for $($modelState.Model) on task '$taskName'."
            }

            for ($itemIndex = $nextIndex; $itemIndex -lt ($nextIndex + $currentChunkSize); $itemIndex++) {
                $selectedTaskState.CompletedSet.Add($itemIndex) | Out-Null
            }
            while ($selectedTaskState.CompletedSet.Contains($nextIndex)) {
                $nextIndex++
            }
            $selectedTaskState.NextIndex = $nextIndex

            if ($DelayBetweenChunksSeconds -gt 0 -and $nextIndex -lt $taskTarget) {
                Start-Sleep -Seconds $DelayBetweenChunksSeconds
            }
        }

        if ($stopRequested) {
            break
        }
    }

    if ($stopRequested -or -not $continuousMode) {
        break
    }

    if ($RunUntilStopped) {
        $moreWork = @($modelStates | ForEach-Object {
            @($_.TaskStates.Values | Where-Object { -not $_.Exhausted })
        }).Count -gt 0
    }
    else {
        $moreWork = $false
        foreach ($modelState in $modelStates) {
            foreach ($taskName in $taskNames) {
                if ($modelState.TaskStates[$taskName].NextIndex -lt $MaxItemsPerTaskPerModel) {
                    $moreWork = $true
                    break
                }
            }
            if ($moreWork) {
                break
            }
        }
    }
}

if ($stopRequested) {
    Write-Host "Reached MaxChunks=$MaxChunks."
}
