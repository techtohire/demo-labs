#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Telegraf 1.40.2, stateful firewall rules, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-telegraf-secops-syslog-telemetry-pipeline")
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
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", f"command -v {sentinel}"], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-Sensor", "Edge-FRR-FW", "SOC-Telegraf", "WAN-Spoofer")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Install required tools via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "tcpdump", "tcpdump curl")
    provision_pkgs(cids["SOC-Telegraf"], "eth1", "telegraf", "telegraf curl")
    provision_pkgs(cids["Prod-Sensor"], "eth1", "curl", "curl")
    provision_pkgs(cids["WAN-Spoofer"], "eth1", "curl", "curl")
    print("[setup] Packages installed cleanly (Telegraf, curl, tcpdump).")

    # 2. Tear down temporary OOB interfaces so the lab runs completely air-gapped
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["SOC-Telegraf"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Prod-Sensor"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["WAN-Spoofer"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.61.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.61.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.61.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Prod-Sensor"],
        "ip addr flush dev eth0; ip addr add 10.61.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.61.10.1",
    )
    dexec(
        cids["SOC-Telegraf"],
        "ip addr flush dev eth0; ip addr add 172.16.61.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.61.1",
    )
    dexec(
        cids["WAN-Spoofer"],
        "ip addr flush dev eth0; ip addr add 10.61.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.61.30.1",
    )

    # 4. Deploy Edge-FRR-FW segmentation policy
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # 5. Deploy Telegraf configuration & start daemon on SOC-Telegraf
    dexec(cids["SOC-Telegraf"], "mkdir -p /etc/telegraf /var/log/telegraf && rm -f /var/log/telegraf/secops-clean.jsonl")
    dcp(DEMO_DIR / "configs" / "telegraf.conf", cids["SOC-Telegraf"], "/etc/telegraf/telegraf.conf")
    dexec(cids["SOC-Telegraf"], "pkill -x telegraf || true")
    dexec(cids["SOC-Telegraf"], "nohup telegraf --config /etc/telegraf/telegraf.conf >/var/log/telegraf/agent.log 2>&1 </dev/null &")
    time.sleep(3)

    ver = dexec(cids["SOC-Telegraf"], "telegraf --version")
    ready = dexec(cids["SOC-Telegraf"], "curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:9273/metrics")
    if ready != "200":
        log = dexec(cids["SOC-Telegraf"], "cat /var/log/telegraf/agent.log", check=False)
        raise RuntimeError(f"Telegraf :9273 not ready (HTTP {ready}): {log}")

    print(f"[setup] {ver} live on SOC-Telegraf (:8080, :6514, :9273) & air-gapped!")


if __name__ == "__main__":
    main()
