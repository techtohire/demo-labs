#!/usr/bin/env python3
"""Edge-FRR Firewall Sensor — watches iptables-nft edge_portscan_drop and publishes to ntfy with write-only token."""
import os
import subprocess
import time
import urllib.request

NTFY_URL = os.environ.get("NTFY_URL", "http://10.28.30.10:8085/soc-alerts")
TOKEN = os.environ["NTFY_EDGE_TOKEN"]


def read_drop_count():
    try:
        out = subprocess.check_output(["iptables-nft", "-L", "FORWARD", "-v", "-n", "-x"], text=True)
        for line in out.splitlines():
            if "edge_portscan_drop" in line and "DROP" in line:
                return int(line.split()[0])
    except Exception:
        pass
    return 0


def publish(title, message, priority, tags):
    req = urllib.request.Request(
        NTFY_URL,
        data=message.encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Title": title,
            "Priority": str(priority),
            "Tags": tags,
        },
    )
    with urllib.request.urlopen(req, timeout=3) as resp:
        resp.read()


def main():
    alerted = False
    while True:
        drops = read_drop_count()
        if drops >= 3 and not alerted:
            try:
                publish(
                    "[MITRE T1046] Edge-FRR Port Scan Drops Detected",
                    f"Edge-FRR iptables-nft dropped {drops} unauthorized WAN->DMZ TCP/22,8443 scan packets.",
                    4,
                    "warning,mitre-t1046,edge-frr",
                )
                alerted = True
            except Exception:
                pass
        time.sleep(1.0)


if __name__ == "__main__":
    main()
