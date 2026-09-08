function Get-BenchmarkResultsRoot {
    param([string]$Root, [string]$HarnessPath, [string]$PythonExe, [int]$MaxGenToks)
    $configScript = Join-Path $Root 'benchmark_config.py'
    $result = & $PythonExe $configScript --root $Root --harness $HarnessPath --max-gen-toks $MaxGenToks
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not fingerprint benchmark configuration.'
    }
    return [string]$result
}

function Get-BenchmarkContextModelName {
    param([Parameter(Mandatory = $true)][string]$Model, [Parameter(Mandatory = $true)][int]$ContextSize)
    $suffix = "-ctx$ContextSize"
    if ($Model.EndsWith($suffix, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $Model
    }
    return "$Model$suffix"
}

function Ensure-BenchmarkContextModel {
    param(
        [Parameter(Mandatory = $true)][string]$Model,
        [Parameter(Mandatory = $true)][int]$ContextSize
    )
    if ($ContextSize -lt 4096) {
        throw 'The benchmark context size must be at least 4096 tokens.'
    }

    $contextModel = Get-BenchmarkContextModelName -Model $Model -ContextSize $ContextSize
    $existingModelfile = @(& ollama show --modelfile $contextModel 2>$null) -join "`n"
    if ($LASTEXITCODE -eq 0 -and $existingModelfile -match "(?im)^PARAMETER\s+num_ctx\s+$ContextSize\s*$") {
        return $contextModel
    }

    $temporaryModelfile = [System.IO.Path]::GetTempFileName()
    try {
        $contents = "FROM $Model`r`nPARAMETER num_ctx $ContextSize`r`n"
        [System.IO.File]::WriteAllText($temporaryModelfile, $contents, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Preparing Ollama context model $contextModel with num_ctx=$ContextSize."
        & ollama create $contextModel -f $temporaryModelfile
        if ($LASTEXITCODE -ne 0) {
            throw "Could not create Ollama context model $contextModel from $Model."
        }
    }
    finally {
        if (Test-Path -LiteralPath $temporaryModelfile) {
            Remove-Item -LiteralPath $temporaryModelfile -Force
        }
    }
    return $contextModel
}

function Get-BenchmarkInventory {
    # IPv4 avoids localhost resolution/IPv6 fallback delays on Windows.
    $uri = 'http://127.0.0.1:11434/api/tags'
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            $inventory = Invoke-RestMethod -Uri $uri -Method Get -TimeoutSec 30 -ErrorAction Stop
            if ($null -eq $inventory.models) {
                throw 'The Ollama response did not contain a model inventory.'
            }
            return $inventory
        }
        catch {
            if ($attempt -eq 3) {
                throw "Cannot read Ollama model identities at $uri after 3 attempts (30-second timeout each). Check that Ollama is running and responsive, then rerun the benchmark. No unverified model identity will be used. Last error: $($_.Exception.Message)"
            }
            Write-Warning "Ollama inventory request $attempt/3 failed: $($_.Exception.Message). Retrying in 2 seconds."
            Start-Sleep -Seconds 2
        }
    }
}

function Get-BenchmarkModelPath {
    param([string]$ResultsRoot, [string]$Model, [object]$Inventory)
    if ($null -eq $Inventory) {
        $Inventory = Get-BenchmarkInventory
    }
    $canonical = if ($Model -notmatch ':') { "${Model}:latest" } else { $Model }
    $entry = @($Inventory.models | Where-Object { $_.name -eq $canonical -or $_.model -eq $canonical })
    if ($entry.Count -ne 1 -or $entry[0].digest -notmatch '^(sha256:)?[0-9a-f]{64}$') {
        throw "Cannot resolve an unambiguous local model digest for $Model."
    }
    $digest = $entry[0].digest -replace '^sha256:', ''
    $slug = $Model -replace '[:/]', '-'
    return Join-Path $ResultsRoot "$slug-$digest"
}
