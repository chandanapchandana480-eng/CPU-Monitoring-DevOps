import logging
import os
import sys
import time
from datetime import datetime
from http.server import ThreadingHTTPServer
from threading import Thread

import psutil
from prometheus_client import Counter, Gauge, REGISTRY
from prometheus_client.exposition import MetricsHandler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
LOGGER = logging.getLogger("cpu_monitor")
SCRAPE_PORT = int(os.getenv("METRICS_PORT", "8000"))
METRICS_HOST = os.getenv("METRICS_HOST", "0.0.0.0")
UPDATE_INTERVAL = max(1.0, float(os.getenv("UPDATE_INTERVAL_SECONDS", "5")))
MONITOR_SCOPE = os.getenv("MONITOR_SCOPE", "container")
DISK_PATH = os.getenv("MONITOR_DISK_PATH") or ("C:\\" if os.name == "nt" else "/")

cpu_usage = Gauge("cpu_usage_percent", "CPU usage percentage", ["scope"], unit="percent")
ram_usage = Gauge("ram_usage_percent", "RAM usage percentage", ["scope"], unit="percent")
disk_usage = Gauge("disk_usage_percent", "Disk usage percentage", ["scope", "path"], unit="percent")
cpu_core_usage = Gauge("cpu_core_usage_percent", "CPU usage percentage by logical core", ["scope", "cpu"], unit="percent")
ram_available = Gauge("ram_available_bytes", "Available RAM in bytes", ["scope"], unit="bytes")
disk_free = Gauge("disk_free_bytes", "Free disk space in bytes", ["scope", "path"], unit="bytes")
process_count = Gauge("system_process_count", "Number of processes visible to the monitor", ["scope"])
network_received = Counter("system_network_received_bytes", "Bytes received since the monitor started", ["scope"])
network_sent = Counter("system_network_sent_bytes", "Bytes sent since the monitor started", ["scope"])
collection_success = Gauge("cpu_monitor_collection_success", "Whether the last metric collection succeeded", ["scope"])
last_collection = Gauge("cpu_monitor_last_collection_timestamp_seconds", "Unix timestamp of the last successful metric collection", ["scope"])
collection_success.labels(scope=MONITOR_SCOPE).set(0)
_last_network: tuple[int, int] | None = None
_last_collection_success = False


class MonitorHandler(MetricsHandler.factory(REGISTRY)):
    def do_GET(self) -> None:
        if self.path.split("?", 1)[0].rstrip("/") == "/healthz":
            healthy = _last_collection_success
            payload = b"ok\n" if healthy else b"collecting\n"
            self.send_response(200 if healthy else 503)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        super().do_GET()

    def log_message(self, _format: str, *_args: object) -> None:
        return


def create_metrics_server(host: str = METRICS_HOST, port: int = SCRAPE_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), MonitorHandler)


def collect_metrics() -> None:
    global _last_network, _last_collection_success
    try:
        cpu = psutil.cpu_percent(interval=None)
        cores = psutil.cpu_percent(interval=None, percpu=True)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(DISK_PATH)
        network = psutil.net_io_counters()
        if network is None:
            raise OSError("Network counters are unavailable")
        scope = MONITOR_SCOPE

        cpu_usage.labels(scope=scope).set(cpu)
        ram_usage.labels(scope=scope).set(memory.percent)
        disk_usage.labels(scope=scope, path=DISK_PATH).set(disk.percent)
        for index, value in enumerate(cores):
            cpu_core_usage.labels(scope=scope, cpu=str(index)).set(value)
        ram_available.labels(scope=scope).set(memory.available)
        disk_free.labels(scope=scope, path=DISK_PATH).set(disk.free)
        process_count.labels(scope=scope).set(len(psutil.pids()))

        received, sent = int(network.bytes_recv), int(network.bytes_sent)
        if _last_network is None:
            network_received.labels(scope=scope).inc(0)
            network_sent.labels(scope=scope).inc(0)
        else:
            network_received.labels(scope=scope).inc(max(0, received - _last_network[0]))
            network_sent.labels(scope=scope).inc(max(0, sent - _last_network[1]))
        _last_network = (received, sent)

        last_collection.labels(scope=scope).set(time.time())
        collection_success.labels(scope=scope).set(1)
        _last_collection_success = True
        LOGGER.info("%s | CPU %.1f%% | RAM %.1f%% | Disk %s %.1f%% | processes %s", scope, cpu, memory.percent, DISK_PATH, disk.percent, len(psutil.pids()))
        if cpu > 80:
            LOGGER.warning("%s CPU usage is high: %.1f%% (threshold 80%%)", scope, cpu)
        if memory.percent > 90:
            LOGGER.warning("%s RAM usage is high: %.1f%% (threshold 90%%)", scope, memory.percent)
        if disk.percent > 90:
            LOGGER.warning("%s disk usage is high: %.1f%% (threshold 90%%)", scope, disk.percent)
    except (OSError, ValueError, psutil.Error):
        collection_success.labels(scope=MONITOR_SCOPE).set(0)
        _last_collection_success = False
        raise


def main() -> None:
    try:
        server = create_metrics_server()
    except OSError as exc:
        LOGGER.exception("Could not start metrics and health server on %s:%s: %s", METRICS_HOST, SCRAPE_PORT, exc)
        raise
    Thread(target=server.serve_forever, name="metrics-http", daemon=True).start()
    LOGGER.info("Monitoring %s; metrics at http://%s:%s/metrics and health at /healthz", MONITOR_SCOPE, METRICS_HOST, SCRAPE_PORT)
    psutil.cpu_percent(interval=None)
    psutil.cpu_percent(interval=None, percpu=True)
    try:
        while True:
            started = time.monotonic()
            try:
                collect_metrics()
            except (OSError, ValueError, psutil.Error) as exc:
                LOGGER.exception("Metric collection failed: %s", exc)
            time.sleep(max(0.0, UPDATE_INTERVAL - (time.monotonic() - started)))
    except KeyboardInterrupt:
        LOGGER.info("Monitoring stopped at %s", datetime.now().astimezone().isoformat(timespec="seconds"))
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        LOGGER.error("Monitoring service stopped because of a startup error")
        sys.exit(1)
