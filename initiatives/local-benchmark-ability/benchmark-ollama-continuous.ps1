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
    [int]$TotalItems = 0,
    [int]$ChunkSize = 1,
    [int]$ItemsPerModel = 0,
    [int]$TargetItemsPerModel = 0,
    [int]$MaxGenToks = 512,
    [int]$DelaySeconds = 0,
    [int]$MaxIterations = 0,
    [switch]$ContinueIndefinitely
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

if ($ChunkSize -lt 1 -or $ItemsPerModel -lt 0 -or $TargetItemsPerModel -lt 0 -or $DelaySeconds -lt 0 -or $MaxIterations -lt 0) {
    throw 'ChunkSize must be at least 1; ItemsPerModel, TargetItemsPerModel, DelaySeconds, and MaxIterations must be zero or greater.'
}

if ($ContinueIndefinitely -and $ItemsPerModel -eq 0) {
    throw 'ContinueIndefinitely requires ItemsPerModel greater than zero.'
}

if ($ContinueIndefinitely -and $TotalItems -gt 0) {
    throw 'ContinueIndefinitely cannot be combined with TotalItems; omit TotalItems to run until Ctrl+C or task exhaustion.'
}

$taskNames = @($Tasks -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($taskNames.Count -eq 0) {
    throw 'Tasks must contain at least one task name.'
}

if ($TotalItems -lt 0) {
    throw 'TotalItems must be zero or greater.'
}

if (-not $ContinueIndefinitely -and $TotalItems -eq 0) {
    if ($taskNames.Count -eq 1 -and $taskNames[0] -eq 'gsm8k') {
        $TotalItems = 1319
    }
    else {
        throw 'Specify -TotalItems when using multiple tasks; it is the per-task target per model.'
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
    Resume = $true
}

$invocations = 0
$stopRequested = $false
$taskLabel = $taskNames -join ', '
$itemLimitDescription = if ($TargetItemsPerModel -gt 0 -and $ItemsPerModel -gt 0) {
    "through target $TargetItemsPerModel, then continuously by up to $ItemsPerModel additional items per task per model"
}
elseif ($TargetItemsPerModel -gt 0) {
    "through target $TargetItemsPerModel total items per task per model"
}
elseif ($ItemsPerModel -gt 0) {
    if ($ContinueIndefinitely) {
        "continuously by up to $ItemsPerModel additional items per task per model until Ctrl+C or task exhaustion"
    }
    else {
        "continuously by up to $ItemsPerModel additional items per task per model"
    }
}
else {
    "all $TotalItems items per task per model"
}
Write-Host "Continuous mode started for tasks [$taskLabel] with ChunkSize=$ChunkSize and $itemLimitDescription. Tasks switch after each completed chunk. Press Ctrl+C to stop after the current child invocation."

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

$continuousMode = $ItemsPerModel -gt 0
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

            if ($TargetItemsPerModel -gt 0 -and $ItemsPerModel -eq 0) {
                $taskTarget = [Math]::Min($TargetItemsPerModel, $TotalItems)
            }
            elseif ($ItemsPerModel -gt 0) {
                if ($TargetItemsPerModel -gt 0 -and $nextIndex -lt $TargetItemsPerModel) {
                    if ($ContinueIndefinitely) {
                        $taskTarget = $TargetItemsPerModel
                    }
                    else {
                        $taskTarget = [Math]::Min($TargetItemsPerModel, $TotalItems)
                    }
                }
                else {
                    if ($ContinueIndefinitely) {
                        $taskTarget = $nextIndex + $ItemsPerModel
                    }
                    else {
                        $taskTarget = [Math]::Min($nextIndex + $ItemsPerModel, $TotalItems)
                    }
                }
            }
            else {
                $taskTarget = $TotalItems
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

            if ($MaxIterations -gt 0 -and $invocations -ge $MaxIterations) {
                $stopRequested = $true
                break
            }

            $invocations++
            $currentChunkSize = [Math]::Min($ChunkSize, $taskTarget - $nextIndex)
            $runnerParameters['ChunkSize'] = $currentChunkSize
            $runnerParameters['Tasks'] = $taskName
            Write-Host "Starting invocation $invocations for $($modelState.Model) on $taskName (items $nextIndex-$($nextIndex + $currentChunkSize - 1))"
            $runnerParameters['Models'] = @($modelState.Model)

            & $resolvedRunnerPath @runnerParameters
            if (-not $?) {
                if ($ContinueIndefinitely) {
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

            if ($DelaySeconds -gt 0 -and $nextIndex -lt $taskTarget) {
                Start-Sleep -Seconds $DelaySeconds
            }
        }

        if ($stopRequested) {
            break
        }
    }

    if ($stopRequested -or -not $continuousMode) {
        break
    }

    if ($ContinueIndefinitely) {
        $moreWork = @($modelStates | ForEach-Object {
            @($_.TaskStates.Values | Where-Object { -not $_.Exhausted })
        }).Count -gt 0
    }
    else {
        $moreWork = $false
        foreach ($modelState in $modelStates) {
            foreach ($taskName in $taskNames) {
                if ($modelState.TaskStates[$taskName].NextIndex -lt $TotalItems) {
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
    Write-Host "Reached MaxIterations=$MaxIterations."
}
