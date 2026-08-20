[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = 'Stop'
$installRoot = Join-Path $env:LOCALAPPDATA 'AI-Learn\YT-Edge-Cookie-Bridge'
$registryPath = 'HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\com.ai_learn.yt_edge_cookie_bridge'

if ($PSCmdlet.ShouldProcess($registryPath, 'Remove native messaging registration')) {
    Remove-Item -LiteralPath $registryPath -Recurse -Force -ErrorAction SilentlyContinue
}
if ($PSCmdlet.ShouldProcess($installRoot, 'Remove installed bridge files')) {
    Remove-Item -LiteralPath $installRoot -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host 'Remove YT Clip Cookie Bridge from edge://extensions to finish uninstalling.'

