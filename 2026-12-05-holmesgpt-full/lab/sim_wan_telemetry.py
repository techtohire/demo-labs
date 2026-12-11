"""Isolated loopback WAN-Link SRE telemetry API (127.0.0.1:18192) for HolmesGPT RCA lab."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

DATA = {
    "/alerts": {
        "status": "firing",
        "alerts": [
            {
                "name": "WANPrimaryPacketLossCritical",
                "severity": "critical",
                "device": "edge-rtr-01.lab.internal",
                "interface": "et-0/0/0",
                "peer_isp": "ISP-A (AS 64512)",
                "firing_since": "2026-12-05T14:16:00Z",
                "summary": "Packet loss 18.4% and 412 CRC errors on primary WAN uplink et-0/0/0",
            }
        ],
    },
    "/metrics": {
        "device": "edge-rtr-01.lab.internal",
        "interfaces": {
            "et-0/0/0": {
                "role": "WAN-PRIMARY",
                "ip": "198.51.100.1/30",
                "utilization_pct": 94.8,
                "packet_loss_pct": 18.4,
                "latency_ms": 112.5,
                "crc_errors_15m": 412,
                "optical_rx_dbm": -26.4,
                "optical_rx_alarm_threshold_dbm": -14.0,
                "status": "degraded",
            },
            "et-0/0/1": {
                "role": "WAN-BACKUP",
                "ip": "203.0.113.1/30",
                "utilization_pct": 14.2,
                "packet_loss_pct": 0.0,
                "latency_ms": 11.8,
                "crc_errors_15m": 0,
                "optical_rx_dbm": -5.1,
                "optical_rx_alarm_threshold_dbm": -14.0,
                "status": "healthy",
            },
        },
    },
    "/logs": {
        "device": "edge-rtr-01.lab.internal",
        "recent_syslogs": [
            "2026-12-05T14:12:41Z edge-rtr-01 CHASSISD_XCVR_RX_POWER_LOW_ALARM: et-0/0/0 SFP+ RX power dropped from -4.9 dBm to -26.4 dBm",
            "2026-12-05T14:14:09Z edge-rtr-01 IFD_CRC_ERRORS: et-0/0/0 input CRC errors climbing rapidly (412 errors in 15m)",
            "2026-12-05T14:16:02Z edge-rtr-01 RPD_BGP_NEIGHBOR_STATE_CHANGED: peer 198.51.100.2 (AS 64512) flapping Hold Timer Expired",
        ],
    },
    "/changes": {
        "recent_tickets": [
            {
                "ticket_id": "CHG-4418",
                "completed_at": "2026-12-05T14:12:00Z",
                "location": "DC1 Rack B-04 Patch Panel",
                "engineer": "field-ops-team",
                "summary": "Re-dressed LC-LC single-mode fiber jumpers on Panel B-04 ports 1-4 (includes edge-rtr-01 et-0/0/0 uplink)",
            }
        ]
    },
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/bundle":
            body = json.dumps(
                {
                    "alerts": DATA["/alerts"],
                    "metrics": DATA["/metrics"],
                    "logs": DATA["/logs"],
                    "changes": DATA["/changes"],
                },
                indent=2,
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in DATA:
            body = json.dumps(DATA[path], indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18192
    srv = HTTPServer(("127.0.0.1", port), Handler)
    print(f"[SIM] WAN Telemetry API listening on http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()
