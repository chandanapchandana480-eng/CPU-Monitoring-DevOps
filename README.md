# Real-Time Host and Container Monitoring

A local DevOps project that compares Windows host resources with the Python monitor container. It uses Python/psutil, Docker Compose, Prometheus, and Grafana.

## Start the stack on Windows

1. Start Docker Desktop and wait for the engine to be ready.
2. In PowerShell, switch to this folder and start the containers:

   ```powershell
   .\start.ps1
   ```

3. In a second PowerShell window, start the Windows host exporter:

   ```powershell
   .\start-host-monitor.ps1
   ```

   The first run creates `.venv-host` and installs the two packages in `requirements.txt`. The monitor runs in the background and writes logs under `logs/`.
4. Open Grafana at <http://localhost:3001> (`admin` / `admin` on a new local setup), then browse to **DevOps Monitoring → Host & Container Resource Monitoring**.

The Dockerized exporter monitors the container environment on port 8000. The native Windows exporter monitors the actual PC on port 8001. Prometheus scrapes both every five seconds through `host.docker.internal`. If Windows Firewall asks about Python, allow access on your private network so Docker Desktop can scrape the host exporter; do not allow public network access.

## What the dashboard shows

- Windows host CPU, RAM, and disk usage gauges.
- Host-versus-container CPU, RAM, and disk history.
- Windows host availability, container exporter availability, and last collection age.
- Per-core CPU use, network receive/send throughput, available RAM, free disk space, and process count.
- Five-second refresh.

The `/healthz` endpoint reports exporter health; `/metrics` provides Prometheus metrics. Local endpoints are <http://localhost:8001/healthz> for Windows host health and <http://localhost:8000/metrics> for container metrics.


## Architecture

```mermaid
flowchart LR
    WH[Windows host] -->|psutil, port 8001| P[Prometheus]
    subgraph DC[Docker Compose]
      C[Python container exporter, port 8000] --> P
      P -->|PromQL| G[Grafana dashboard, port 3001]
    end
    P -->|5 second scrapes| WH
```

The host exporter runs natively so its measurements describe Windows itself. The container exporter measures the Docker container separately. Prometheus keeps the time series, and Grafana compares both scopes.

## Short presentation demo

1. Start Docker Compose, then run `start-host-monitor.ps1`.
2. Show both targets **UP** at <http://localhost:9090/targets>.
3. Open the Grafana dashboard and point out host-versus-container resource history, per-core CPU, network traffic, and exporter freshness.
4. Open <http://localhost:9090/alerts> to show CPU, RAM, disk, and service-health rules.
5. Show the passing unit tests with the command in **Tests and CI**.

## Alerts

Prometheus alerts on CPU above 80%, RAM above 90%, disk above 90%, unreachable host/container exporters, or failed metric collection. Review pending and firing rules at <http://localhost:9090/alerts>. Rules are visible in Prometheus. Email/chat notifications require configuring an Alertmanager destination.

## Tests and CI

Run the Python unit tests in the container image:

```powershell
docker compose run --rm cpu-monitor python -m unittest discover -s tests -v
```

GitHub Actions runs the same tests and a Python syntax check on pushes and pull requests.

## Stop, restart, and logs

```powershell
.\stop.ps1                  # stop the host exporter and Compose services
.\start.ps1                 # rebuild/restart the Compose stack
.\start-host-monitor.ps1    # start the native Windows exporter again
Get-Content .\logs\host-monitor.log -Wait
```

`docker compose down` keeps the named Prometheus and Grafana data volumes. The host exporter PID and virtual environment are ignored by Git.
