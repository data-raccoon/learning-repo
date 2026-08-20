[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$initiativeRoot = $PSScriptRoot
$installRoot = Join-Path $env:LOCALAPPDATA 'AI-Learn\YT-Edge-Cookie-Bridge'
$hostRoot = Join-Path $installRoot 'host'
$extensionRoot = Join-Path $installRoot 'extension'
$hostProject = Join-Path $initiativeRoot 'native-host\YtEdgeCookieBridge.Host.csproj'
$hostExecutable = Join-Path $hostRoot 'yt-edge-cookie-bridge-host.exe'
$nativeManifest = Join-Path $installRoot 'native-host-manifest.json'
$extensionId = 'jnijhkknjlfjnkbcfbdakhmfafjcfgcl'
$registryPath = 'HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\com.ai_learn.yt_edge_cookie_bridge'

New-Item -ItemType Directory -Path $installRoot -Force | Out-Null
New-Item -ItemType Directory -Path $hostRoot -Force | Out-Null

dotnet publish $hostProject `
    --configuration Release `
    --runtime win-x64 `
    --self-contained false `
    -p:PublishSingleFile=true `
    --output $hostRoot
if ($LASTEXITCODE -ne 0) {
    throw 'Native host build failed'
}

if (Test-Path -LiteralPath $extensionRoot) {
    Remove-Item -LiteralPath $extensionRoot -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $initiativeRoot 'extension') -Destination $extensionRoot -Recurse

$manifest = [ordered]@{
    name = 'com.ai_learn.yt_edge_cookie_bridge'
    description = 'AI-Learn YouTube Edge cookie bridge'
    path = $hostExecutable
    type = 'stdio'
    allowed_origins = @("chrome-extension://$extensionId/")
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $nativeManifest -Encoding utf8

New-Item -Path $registryPath -Force | Out-Null
Set-Item -Path $registryPath -Value $nativeManifest

Write-Host ''
Write-Host 'Native host installed.' -ForegroundColor Green
Write-Host "Extension ID: $extensionId"
Write-Host "Extension folder: $extensionRoot"
Write-Host ''
Write-Host 'One-time Edge step:' -ForegroundColor Yellow
Write-Host '  1. Open edge://extensions and enable Developer mode.'
Write-Host '  2. Select Load unpacked and choose the extension folder above.'
Write-Host 'After that, extraction is automatic while Edge is running.'

Start-Process 'msedge.exe' 'edge://extensions'
Start-Process 'explorer.exe' "/select,`"$extensionRoot\manifest.json`""

