$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
foreach ($name in @('benchmark-ollama.ps1', 'benchmark-ollama-continuous.ps1', 'benchmark-common.ps1')) {
    $tokens = $null
    $parseErrors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $root $name), [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors.Count -gt 0) {
        throw "$name failed syntax validation: $parseErrors"
    }
}
. (Join-Path $root 'benchmark-common.ps1')

# Mock only the model inventory: no server, generation or filesystem writes.
function Invoke-RestMethod {
    param($Uri, $Method, $TimeoutSec, $ErrorAction)
    $script:requestCount++
    if ($Uri -ne 'http://127.0.0.1:11434/api/tags' -or $TimeoutSec -ne 30 -or $ErrorAction -ne 'Stop') {
        throw 'Unexpected inventory request configuration.'
    }
    if ($script:requestCount -le $script:failuresBeforeSuccess) {
        throw 'Simulated timeout'
    }
    return @{ models = @(@{
        name = 'sample:latest'
        digest = $script:testDigest
    }) }
}
function Start-Sleep {
    param($Seconds)
    $script:sleepCount++
}
$script:requestCount = 0
$script:failuresBeforeSuccess = 0
$script:sleepCount = 0
$script:testDigest = 'a' * 64
$first = Get-BenchmarkModelPath -ResultsRoot $root -Model 'sample'
$same = Get-BenchmarkModelPath -ResultsRoot $root -Model 'sample'
if ($first -ne $same) { throw 'Model result paths must be deterministic.' }
$script:testDigest = 'b' * 64
$changed = Get-BenchmarkModelPath -ResultsRoot $root -Model 'sample'
if ($first -eq $changed) { throw 'Replacing a model must isolate its results.' }
$rejected = $false
try {
    $null = Get-BenchmarkModelPath -ResultsRoot $root -Model 'missing'
}
catch {
    $rejected = $true
}
if (-not $rejected) { throw 'Missing model identity must fail closed.' }

$script:requestCount = 0
$script:failuresBeforeSuccess = 2
$script:sleepCount = 0
$inventory = Get-BenchmarkInventory
if ($script:requestCount -ne 3 -or $script:sleepCount -ne 2) {
    throw 'Transient failures must retry and recover on the third attempt.'
}
$null = Get-BenchmarkModelPath -ResultsRoot $root -Model 'sample' -Inventory $inventory
if ($script:requestCount -ne 3) { throw 'A supplied inventory must not trigger another request.' }

$script:requestCount = 0
$script:failuresBeforeSuccess = 10
$script:sleepCount = 0
$rejected = $false
try {
    $null = Get-BenchmarkModelPath -ResultsRoot $root -Model 'sample'
}
catch {
    $rejected = $_.Exception.Message -like '*after 3 attempts*'
}
if (-not $rejected -or $script:requestCount -ne 3 -or $script:sleepCount -ne 2) {
    throw 'Persistent failures must stop after three attempts, without using stale identities.'
}
Write-Host 'PASS: runner syntax, model identity isolation, inventory reuse, timeout recovery, bounded failure.'
