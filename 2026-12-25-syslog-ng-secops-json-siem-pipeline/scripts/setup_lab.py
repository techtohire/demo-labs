#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Syslog-NG 3.36 JSON SIEM Collector, Prod-Sensor, and 3-Zone Edge-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-syslog-ng-secops-json-siem-pipeline")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    out = (res.stdout + res.stderr).strip()
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{out}")
    return res.returncode, out


def wait_container(pid: str, name: str) -> str:
    for _ in range(30):
        nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
        cid = nodes[name].get("properties", {}).get("container_id")
        if cid:
            return cid
        time.sleep(0.5)
    raise RuntimeError(f"Container ID missing for {name}")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    if projs[0].get("status") != "opened":
        api("POST", f"/v2/projects/{pid}/open")

    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started" and n.get("node_type") in ("docker", "nat", "ethernet_switch"):
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(2.0)

    cids = {k: wait_container(pid, k) for k in ("Prod-Sensor", "Edge-FRR-FW", "Syslog-NG-Hub", "WAN-Spoofer")}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Prod-Sensor": "eth1", "Edge-FRR-FW": "eth3", "Syslog-NG-Hub": "eth1", "WAN-Spoofer": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    dexec(cids["Syslog-NG-Hub"], "apk add --no-cache syslog-ng syslog-ng-json >/dev/null && syslog-ng --version | head -n 2")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["Prod-Sensor"], "apk add --no-cache netcat-openbsd python3 >/dev/null")
    dexec(cids["WAN-Spoofer"], "apk add --no-cache netcat-openbsd >/dev/null")
    print("[setup] Syslog-NG + json module, iptables-nft, tcpdump & netcat provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed zones
    dexec(cids["Prod-Sensor"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.82.10.10/24 dev eth0; ip route replace default via 10.82.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.82.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.82.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.82.30.1/24 dev eth2",
    )
    dexec(cids["Syslog-NG-Hub"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.82.10/24 dev eth0; ip route replace default via 172.16.82.1")
    dexec(cids["WAN-Spoofer"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.82.30.10/24 dev eth0; ip route replace default via 10.82.30.1")

    # Apply Edge-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # Configure & start Syslog-NG on Syslog-NG-Hub
    dexec(cids["Syslog-NG-Hub"], "mkdir -p /var/log/secops /var/lib/syslog-ng && killall syslog-ng 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "syslog-ng.conf"), f"{cids['Syslog-NG-Hub']}:/etc/syslog-ng/syslog-ng.conf"], check=True)
    dexec(cids["Syslog-NG-Hub"], "syslog-ng -s -f /etc/syslog-ng/syslog-ng.conf && nohup syslog-ng -F -f /etc/syslog-ng/syslog-ng.conf >/var/log/syslog-ng-daemon.log 2>&1 </dev/null &")
    time.sleep(1.5)
    print("[setup] Syslog-NG 3.36 JSON SIEM Collector + 3-zone Edge-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
