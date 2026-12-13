$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv-host\Scripts\python.exe"
$pidFile = Join-Path $PSScriptRoot ".host-monitor.pid"
$logDir = Join-Path $PSScriptRoot "logs"

if (Test-Path $pidFile) {
    $existingPid = 0
    [void][int]::TryParse((Get-Content -Raw $pidFile), [ref]$existingPid)
    if ($existingPid -gt 0) {
        $existingProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $existingPid" -ErrorAction SilentlyContinue
        $expectedPython = Join-Path $PSScriptRoot ".venv-host\Scripts\python.exe"
        if ($existingProcess.ExecutablePath -eq $expectedPython -and $existingProcess.CommandLine -like "*cpu_monitor.py*") {
            Write-Host "Host monitor is already running (PID $existingPid)."
            exit 0
        }
    }
}

if (-not (Test-Path $python)) {
    py -3.14 -m venv (Join-Path $PSScriptRoot ".venv-host")
    if ($LASTEXITCODE -ne 0) { throw "Python 3.14 was not found. Install Python 3.14 and try again." }
}
& $python -c "import psutil, prometheus_client" 2>$null
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Could not install the host monitor dependencies." }
}
New-Item -ItemType Directory -Force $logDir | Out-Null

$oldPort = $env:METRICS_PORT
$oldHost = $env:METRICS_HOST
$oldScope = $env:MONITOR_SCOPE
$oldInterval = $env:UPDATE_INTERVAL_SECONDS
try {
    $env:METRICS_PORT = "8001"
    $env:METRICS_HOST = "0.0.0.0"
    $env:MONITOR_SCOPE = "host"
    $env:UPDATE_INTERVAL_SECONDS = "5"
    $process = Start-Process -FilePath $python -ArgumentList "cpu_monitor.py" -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDir "host-monitor.log") -RedirectStandardError (Join-Path $logDir "host-monitor-error.log")
    Set-Content -Path $pidFile -Value $process.Id -Encoding ascii
} finally {
    $env:METRICS_PORT = $oldPort
    $env:METRICS_HOST = $oldHost
    $env:MONITOR_SCOPE = $oldScope
    $env:UPDATE_INTERVAL_SECONDS = $oldInterval
}
Start-Sleep -Seconds 2
try {
    Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8001/healthz" -TimeoutSec 5 | Out-Null
    Write-Host "Windows host monitor is running on port 8001."
    Write-Host "Log: $logDir\host-monitor.log"
} catch {
    throw "Host monitor did not become healthy. Check logs\host-monitor-error.log."
}
