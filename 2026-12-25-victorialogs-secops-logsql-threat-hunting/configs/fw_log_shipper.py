#!/usr/bin/env python3
"""Edge-FRR-FW kernel iptables-nft DROP telemetry shipper -> VictoriaLogs JSONL ingestion (:9428)."""
import json
import os
import subprocess
import time
import urllib.request

VLOGS_URL = os.environ.get(
    "VLOGS_URL",
    "http://10.32.10.10:9428/insert/jsonline?_stream_fields=service,event_type&_msg_field=_msg",
)


def read_drop_counts():
    res = subprocess.run(["iptables-nft", "-L", "FORWARD", "-v", "-n"], capture_output=True, text=True)
    counts = {"soc_tamper": 0, "dmz_shadow": 0}
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 9 and parts[2] == "DROP" and parts[0].isdigit():
            pkts = int(parts[0])
            if "10.32.10.0/24" in line:
                counts["soc_tamper"] += pkts
            elif "8444" in line:
                counts["dmz_shadow"] += pkts
    return counts


def ship_events(events):
    if not events:
        return
    body = "".join(json.dumps(e) + "\n" for e in events).encode()
    req = urllib.request.Request(VLOGS_URL, data=body, headers={"Content-Type": "application/stream+json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            resp.read()
    except Exception:
        pass


def main():
    prev = {"soc_tamper": 0, "dmz_shadow": 0}
    while True:
        cur = read_drop_counts()
        events = []
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for key, desc in (
            ("soc_tamper", "Perimeter DROP: WAN direct access to SOC VictoriaLogs blocked"),
            ("dmz_shadow", "Perimeter DROP: WAN port-scan probe to shadow DMZ port 8444 blocked"),
        ):
            delta = cur[key] - prev[key]
            if delta > 0:
                for _ in range(min(delta, 25)):
                    events.append({
                        "_time": now,
                        "service": "edge-frr-fw",
                        "event_type": f"fw_drop_{key}",
                        "mitre_id": "T1046",
                        "src_ip": "10.32.30.10",
                        "action": "DROP",
                        "_msg": desc,
                    })
                prev[key] = cur[key]
            elif cur[key] < prev[key]:
                prev[key] = cur[key]
        ship_events(events)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
