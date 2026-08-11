# Start a local HTTP server to view the Rhein Pegel weekly chart
# Usage: Run this script in PowerShell, then open http://localhost:8000/weekly_chart.html

$serverPath = "$PSScriptRoot"
Set-Location -Path $serverPath

Write-Host "Starting HTTP server in: $serverPath"
Write-Host "Open your browser to: http://localhost:8000/weekly_chart.html"
Write-Host "Press Ctrl+C to stop the server"
Write-Host ""

& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m http.server 8000