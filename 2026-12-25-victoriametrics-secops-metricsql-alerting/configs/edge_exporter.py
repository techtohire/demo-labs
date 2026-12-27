#!/usr/bin/env python3
"""Edge-FRR SecOps Firewall & Interface Telemetry Exporter on :9100."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess


def read_fw_drops():
    try:
        out = subprocess.check_output(
            ["iptables-nft", "-L", "FORWARD", "-v", "-n", "-x"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            if "wan_dmz_flood_drop" in line and "DROP" in line:
                cols = line.split()
                return int(cols[0]), int(cols[1])
    except Exception:
        pass
    return 0, 0


def read_iface_stats():
    stats = []
    try:
        with open("/proc/net/dev", "r", encoding="utf-8") as fh:
            for line in fh.readlines()[2:]:
                if ":" not in line:
                    continue
                iface, rest = line.split(":", 1)
                iface = iface.strip()
                if iface not in ("eth0", "eth1", "eth2"):
                    continue
                cols = rest.split()
                stats.append((iface, int(cols[0]), int(cols[1]), int(cols[8]), int(cols[9])))
    except Exception:
        pass
    return stats


class EdgeExporter(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        if self.path != "/metrics":
            self.send_response(404)
            self.end_headers()
            return
        pkts, nbytes = read_fw_drops()
        lines = [
            "# HELP secops_edge_nft_dropped_packets_total Packets dropped by Edge-FRR firewall flood guard",
            "# TYPE secops_edge_nft_dropped_packets_total counter",
            f'secops_edge_nft_dropped_packets_total{{rule="wan_dmz_flood_drop"}} {pkts}',
            "# HELP secops_edge_nft_dropped_bytes_total Bytes dropped by Edge-FRR firewall flood guard",
            "# TYPE secops_edge_nft_dropped_bytes_total counter",
            f'secops_edge_nft_dropped_bytes_total{{rule="wan_dmz_flood_drop"}} {nbytes}',
            "# HELP secops_edge_iface_rx_packets_total Router interface RX packet counter",
            "# TYPE secops_edge_iface_rx_packets_total counter",
            "# HELP secops_edge_iface_tx_packets_total Router interface TX packet counter",
            "# TYPE secops_edge_iface_tx_packets_total counter",
        ]
        for iface, rx_b, rx_p, tx_b, tx_p in read_iface_stats():
            lines.append(f'secops_edge_iface_rx_packets_total{{interface="{iface}"}} {rx_p}')
            lines.append(f'secops_edge_iface_tx_packets_total{{interface="{iface}"}} {tx_p}')
        body = ("\n".join(lines) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9100), EdgeExporter).serve_forever()
