#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Rsyslog 8.2204.1, Edge-FRR-FW anti-spoof TCP/514 policy & air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-rsyslog-secops-segmented-severity-router")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid[:12]} failed ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}")
    return (res.stdout + res.stderr).strip()


def dcp(src: Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def provision_pkgs(cid: str, oob_iface: str, sentinel: str, pkgs: str):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", sentinel], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip route del default 2>/dev/null || true; ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started":
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-App", "Edge-FRR-FW", "Rsyslog-SecOps-Hub", "WAN-Spoofer")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision Rsyslog 8.2204.1, netcat & tcpdump via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Rsyslog-SecOps-Hub"], "eth1", "command -v rsyslogd", "rsyslog")
    provision_pkgs(cids["Prod-App"], "eth1", "command -v nc", "netcat-openbsd")
    provision_pkgs(cids["WAN-Spoofer"], "eth1", "command -v nc", "netcat-openbsd")
    print("[setup] Rsyslog, netcat, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    for n in ("Prod-App", "Rsyslog-SecOps-Hub", "WAN-Spoofer"):
        dexec(cids[n], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.74.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.74.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.74.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(cids["Prod-App"], "ip addr flush dev eth0; ip addr add 10.74.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.74.10.1")
    dexec(cids["Rsyslog-SecOps-Hub"], "ip addr flush dev eth0; ip addr add 172.16.74.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.74.1")
    dexec(cids["WAN-Spoofer"], "ip addr flush dev eth0; ip addr add 10.74.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.74.30.1")

    # 4. Deploy Edge-FRR-FW policy & Rsyslog SecOps severity router config
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    dcp(DEMO_DIR / "configs" / "rsyslog-secops.conf", cids["Rsyslog-SecOps-Hub"], "/etc/rsyslog.conf")
    dexec(cids["Rsyslog-SecOps-Hub"], "chmod 644 /etc/rsyslog.conf && chown root:root /etc/rsyslog.conf")

    # 5. Start rsyslogd cleanly on TCP/514
    dexec(cids["Rsyslog-SecOps-Hub"], "killall rsyslogd 2>/dev/null || true; rm -rf /var/log/secops /var/run/rsyslogd.pid && mkdir -p /var/log/secops && chmod 755 /var/log/secops")
    dexec(cids["Rsyslog-SecOps-Hub"], "rsyslogd -x -f /etc/rsyslog.conf -i /var/run/rsyslogd.pid")
    time.sleep(1.0)

    ver = dexec(cids["Rsyslog-SecOps-Hub"], "rsyslogd -v | head -n1")
    print(f"[setup] {ver} listening on 172.16.74.10:514 & strictly air-gapped!")


if __name__ == "__main__":
    main()
