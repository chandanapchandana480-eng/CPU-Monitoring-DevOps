import unittest
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import urlopen

import cpu_monitor
from prometheus_client import REGISTRY, generate_latest


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.scope_patch = patch.object(cpu_monitor, "MONITOR_SCOPE", "unit-test")
        self.scope_patch.start()
        cpu_monitor._last_network = None
        cpu_monitor._last_collection_success = False
        cpu_monitor.collection_success.labels(scope="unit-test").set(0)

    def tearDown(self):
        self.scope_patch.stop()

    def test_collects_resource_and_health_metrics(self):
        with patch.object(cpu_monitor.psutil, "cpu_percent", side_effect=[22.5, [20.0, 25.0]]), \
             patch.object(cpu_monitor.psutil, "virtual_memory", return_value=SimpleNamespace(percent=61.0, available=4096)), \
             patch.object(cpu_monitor.psutil, "disk_usage", return_value=SimpleNamespace(percent=40.0, free=8192)), \
             patch.object(cpu_monitor.psutil, "net_io_counters", return_value=SimpleNamespace(bytes_recv=1000, bytes_sent=2000)), \
             patch.object(cpu_monitor.psutil, "pids", return_value=[1, 2, 3]):
            cpu_monitor.collect_metrics()

        output = generate_latest(REGISTRY).decode()
        self.assertIn('cpu_usage_percent{scope="unit-test"} 22.5', output)
        self.assertIn('ram_usage_percent{scope="unit-test"} 61.0', output)
        self.assertIn('cpu_core_usage_percent{cpu="0",scope="unit-test"} 20.0', output)
        self.assertIn('disk_free_bytes{path="/",scope="unit-test"} 8192.0', output)
        self.assertIn('cpu_monitor_collection_success{scope="unit-test"} 1.0', output)
        self.assertIn('system_process_count{scope="unit-test"} 3.0', output)

    def test_network_counters_only_increase_by_new_bytes(self):
        with patch.object(cpu_monitor.psutil, "cpu_percent", side_effect=[1.0, [1.0], 1.0, [1.0]]), \
             patch.object(cpu_monitor.psutil, "virtual_memory", return_value=SimpleNamespace(percent=10.0, available=100)), \
             patch.object(cpu_monitor.psutil, "disk_usage", return_value=SimpleNamespace(percent=10.0, free=100)), \
             patch.object(cpu_monitor.psutil, "net_io_counters", side_effect=[SimpleNamespace(bytes_recv=100, bytes_sent=200), SimpleNamespace(bytes_recv=350, bytes_sent=500)]), \
             patch.object(cpu_monitor.psutil, "pids", return_value=[1]):
            cpu_monitor.collect_metrics()
            cpu_monitor.collect_metrics()
        output = generate_latest(REGISTRY).decode()
        self.assertIn('system_network_received_bytes_total{scope="unit-test"} 250.0', output)
        self.assertIn('system_network_sent_bytes_total{scope="unit-test"} 300.0', output)

    def test_health_endpoint_reports_success(self):
        cpu_monitor.collection_success.labels(scope="unit-test").set(1)
        cpu_monitor.cpu_usage.labels(scope="unit-test").set(55.0)
        cpu_monitor._last_collection_success = True
        server = cpu_monitor.create_metrics_server("127.0.0.1", 0)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/healthz", timeout=2) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b"ok\n")
            with urlopen(f"http://127.0.0.1:{server.server_port}/metrics", timeout=2) as response:
                metrics = response.read().decode()
                self.assertIn('cpu_usage_percent{scope="unit-test"} 55.0', metrics)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_collection_failure_marks_monitor_unhealthy(self):
        with patch.object(cpu_monitor.psutil, "cpu_percent", side_effect=OSError("sample unavailable")):
            with self.assertRaises(OSError):
                cpu_monitor.collect_metrics()
        self.assertFalse(cpu_monitor._last_collection_success)
        output = generate_latest(REGISTRY).decode()
        self.assertIn('cpu_monitor_collection_success{scope="unit-test"} 0.0', output)


if __name__ == "__main__":
    unittest.main()


