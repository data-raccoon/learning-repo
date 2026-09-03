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
    [int]$Limit = 0,
    [int]$StartIndex = 0,
    [int]$ChunkSize = 0,
    [switch]$Resume,
    [switch]$OneExample,
    [int]$MaxGenToks = 512,
    [switch]$SmokeTest
)

$ErrorActionPreference = 'Stop'

$initiativeRoot = $PSScriptRoot
$resultsRoot = Join-Path $initiativeRoot 'results'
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

if (-not (Test-Path -LiteralPath $HarnessPath -PathType Container)) {
    throw "Harness directory not found: $HarnessPath"
}

if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw "Python executable not found: $PythonExe"
}

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'The ollama command is not available on PATH.'
}

if ($OneExample) {
    if ($Limit -gt 0 -or $StartIndex -gt 0 -or ($ChunkSize -gt 0 -and $ChunkSize -ne 1)) {
        throw 'OneExample cannot be combined with Limit, StartIndex, or a ChunkSize other than 1.'
    }

    $Resume = $true
    $ChunkSize = 1
}

if ($Limit -lt 0 -or $StartIndex -lt 0 -or $ChunkSize -lt 0) {
    throw 'Limit, StartIndex, and ChunkSize must be zero or greater.'
}

if ($Limit -gt 0 -and ($StartIndex -gt 0 -or $ChunkSize -gt 0 -or $Resume)) {
    throw 'Use either Limit or chunk/resume mode, not both.'
}

if ($Resume -and $StartIndex -gt 0) {
    throw 'Resume determines StartIndex automatically; omit StartIndex when using Resume.'
}

$taskNames = @($Tasks -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($taskNames.Count -eq 0) {
    throw 'Tasks must contain at least one task name.'
}

if (($Resume -or $ChunkSize -gt 0 -or $StartIndex -gt 0) -and $taskNames.Count -ne 1) {
    throw 'Chunk and resume mode currently require exactly one task in -Tasks.'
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

try {
    $null = Invoke-RestMethod -Uri 'http://localhost:11434/api/tags' -Method Get -TimeoutSec 5
}
catch {
    throw "Ollama API is not reachable at http://localhost:11434: $($_.Exception.Message)"
}

New-Item -ItemType Directory -Path $resultsRoot -Force | Out-Null
$env:OPENAI_API_KEY = 'ollama'

if ($SmokeTest -and $Limit -eq 0) {
    $Limit = 2
}

if ($SmokeTest -and ($Resume -or $ChunkSize -gt 0 -or $StartIndex -gt 0)) {
    throw 'SmokeTest cannot be combined with chunk or resume mode.'
}

Push-Location $HarnessPath
try {
    foreach ($model in $Models) {
        $slug = $model -replace '[:/]', '-'
        $outputPath = Join-Path $resultsRoot $slug
        $modelArgs = "model=$model,base_url=http://localhost:11434/v1/chat/completions,tokenized_requests=False,num_concurrent=1,max_retries=3,timeout=120"

        $chunkMode = $Resume -or $ChunkSize -gt 0 -or $StartIndex -gt 0
        $effectiveStartIndex = $StartIndex
        $effectiveChunkSize = $ChunkSize
        if ($chunkMode -and $effectiveChunkSize -eq 0) {
            $effectiveChunkSize = 5
        }

        if ($Resume) {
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
            '--model', 'local-chat-completions',
            '--model_args', $modelArgs,
            '--tasks', $Tasks,
            '--apply_chat_template',
            '--batch_size', '1',
            '--gen_kwargs', "temperature=0,max_gen_toks=$MaxGenToks",
            '--output_path', $outputPath,
            '--log_samples'
        )

        if ($chunkMode) {
            $sampleIndices = @($effectiveStartIndex..($effectiveStartIndex + $effectiveChunkSize - 1))
            $sampleSpecObject = @{}
            $sampleSpecObject[$taskNames[0]] = $sampleIndices
            $sampleSpec = $sampleSpecObject | ConvertTo-Json -Compress
            # Windows PowerShell strips embedded JSON quotes when passing an
            # argument to a native executable. Escape them for Python's argv
            # parser so lm_eval receives valid JSON.
            $sampleSpecForNative = $sampleSpec -replace '"', '\"'
            $arguments += @('--samples', $sampleSpecForNative)
            Write-Host "Evaluating $model on $Tasks, items $effectiveStartIndex-$($effectiveStartIndex + $effectiveChunkSize - 1)"
        }
        elseif ($Limit -gt 0) {
            $arguments += @('--limit', $Limit.ToString())
            Write-Host "Evaluating $model on $Tasks, first $Limit items"
        }
        else {
            Write-Host "Evaluating $model on $Tasks"
        }

        & $PythonExe @arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Evaluation failed for $model with exit code $LASTEXITCODE"
        }
    }
}
finally {
    Pop-Location
}

Write-Host "Results saved under $resultsRoot"
