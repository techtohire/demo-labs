"""Synthetic WAN uplink Prometheus metrics exporter for the Grafana MCP lab."""
import math
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

START = time.time()


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path != "/metrics":
            self.send_response(404)
            self.end_headers()
            return
        elapsed = max(1.0, time.time() - START)
        wave = math.sin(elapsed / 8.0)
        util_pri = round(94.2 + 2.4 * wave, 2)
        util_bak = round(18.5 + 1.2 * wave, 2)
        bps_pri = int(util_pri * 10_000_000)
        bps_bak = int(util_bak * 10_000_000)
        drops_pri = int(1240 + elapsed * 14.5)
        drops_bak = 0
        lat_pri = round(84.6 + 6.5 * wave, 2)
        lat_bak = round(11.4 + 0.6 * wave, 2)

        body = f"""# HELP netops_uplink_utilization_percent WAN uplink utilization percentage
# TYPE netops_uplink_utilization_percent gauge
netops_uplink_utilization_percent{{router="edge-rtr-01",interface="et-0/0/0",circuit="WAN-PRIMARY",site="dc-east-01"}} {util_pri}
netops_uplink_utilization_percent{{router="edge-rtr-01",interface="et-0/0/1",circuit="WAN-BACKUP",site="dc-east-01"}} {util_bak}
# HELP netops_uplink_bps WAN uplink throughput in bits per second
# TYPE netops_uplink_bps gauge
netops_uplink_bps{{router="edge-rtr-01",interface="et-0/0/0",circuit="WAN-PRIMARY",direction="tx"}} {bps_pri}
netops_uplink_bps{{router="edge-rtr-01",interface="et-0/0/1",circuit="WAN-BACKUP",direction="tx"}} {bps_bak}
# HELP netops_uplink_packet_drops_total Egress queue tail drops counter
# TYPE netops_uplink_packet_drops_total counter
netops_uplink_packet_drops_total{{router="edge-rtr-01",interface="et-0/0/0",circuit="WAN-PRIMARY",direction="egress"}} {drops_pri}
netops_uplink_packet_drops_total{{router="edge-rtr-01",interface="et-0/0/1",circuit="WAN-BACKUP",direction="egress"}} {drops_bak}
# HELP netops_uplink_latency_ms Round-trip latency in milliseconds
# TYPE netops_uplink_latency_ms gauge
netops_uplink_latency_ms{{router="edge-rtr-01",interface="et-0/0/0",circuit="WAN-PRIMARY"}} {lat_pri}
netops_uplink_latency_ms{{router="edge-rtr-01",interface="et-0/0/1",circuit="WAN-BACKUP"}} {lat_bak}
"""
        raw = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args) -> None:
        return


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 9105), MetricsHandler).serve_forever()
