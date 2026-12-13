$ErrorActionPreference = "Stop"
$pidFile = Join-Path $PSScriptRoot ".host-monitor.pid"
if (-not (Test-Path $pidFile)) {
    Write-Host "No host monitor PID file found."
    exit 0
}
$monitorPid = 0
[void][int]::TryParse((Get-Content -Raw $pidFile), [ref]$monitorPid)
$expectedPython = Join-Path $PSScriptRoot ".venv-host\Scripts\python.exe"
if ($monitorPid -gt 0) {
    $monitorProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $monitorPid" -ErrorAction SilentlyContinue
    if ($monitorProcess.ExecutablePath -eq $expectedPython -and $monitorProcess.CommandLine -like "*cpu_monitor.py*") {
        Stop-Process -Id $monitorPid -ErrorAction SilentlyContinue
        Write-Host "Stopped host monitor (PID $monitorPid)."
    } else {
        Write-Host "The saved PID does not identify this project's host monitor; leaving that process alone."
    }
}
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
