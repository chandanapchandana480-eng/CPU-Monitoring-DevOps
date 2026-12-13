$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
docker compose up -d --build
docker compose ps
Write-Host "`nStart the Windows host exporter in another PowerShell window: .\start-host-monitor.ps1"
Write-Host "Grafana:    http://localhost:3001"
Write-Host "Prometheus: http://localhost:9090/targets"
Write-Host "Metrics:    http://localhost:8000/metrics"
