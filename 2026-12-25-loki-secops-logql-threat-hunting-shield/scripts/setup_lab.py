#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Grafana Loki v3.7.11, Edge-FRR-FW anti-spoof policy, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-loki-secops-logql-threat-hunting-shield")
DEMO_DIR = Path(__file__).resolve().parent.parent
LOKI_VERSION = os.environ.get("LOKI_VERSION", "v3.7.11")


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
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-App", "Edge-FRR-FW", "Loki-SecOps-Hub", "WAN-Spoofer")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages & Grafana Loki v3.7.11 binary via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Prod-App"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["WAN-Spoofer"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["Loki-SecOps-Hub"], "eth1", "command -v curl && command -v unzip", "curl unzip")

    chk_loki = subprocess.run(["docker", "exec", cids["Loki-SecOps-Hub"], "sh", "-lc", "test -x /usr/local/bin/loki"], capture_output=True)
    if chk_loki.returncode != 0:
        dexec(cids["Loki-SecOps-Hub"], "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["Loki-SecOps-Hub"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["Loki-SecOps-Hub"],
            f"mkdir -p /usr/local/bin /tmp/loki-dl && "
            f"curl -fsSL -o /tmp/loki-dl/loki.zip https://github.com/grafana/loki/releases/download/{LOKI_VERSION}/loki-linux-amd64.zip && "
            f"unzip -oq /tmp/loki-dl/loki.zip -d /tmp/loki-dl && "
            f"mv /tmp/loki-dl/loki-linux-amd64 /usr/local/bin/loki && "
            f"chmod +x /usr/local/bin/loki && rm -rf /tmp/loki-dl",
        )
    print("[setup] Grafana Loki v3.7.11, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["Prod-App"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Loki-SecOps-Hub"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["WAN-Spoofer"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.69.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.69.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.69.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Prod-App"],
        "ip addr flush dev eth0; ip addr add 10.69.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.69.10.1",
    )
    dexec(
        cids["Loki-SecOps-Hub"],
        "ip addr flush dev eth0; ip addr add 172.16.69.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.69.1",
    )
    dexec(
        cids["WAN-Spoofer"],
        "ip addr flush dev eth0; ip addr add 10.69.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.69.30.1",
    )

    # 4. Deploy Edge-FRR-FW policy, Loki config & Prod-App helper
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    dcp(DEMO_DIR / "configs" / "loki-config.yaml", cids["Loki-SecOps-Hub"], "/etc/loki-config.yaml")
    dcp(DEMO_DIR / "configs" / "push_and_hunt.py", cids["Prod-App"], "/usr/local/bin/push_and_hunt.py")

    # 5. Start Grafana Loki cleanly on Loki-SecOps-Hub (:3100)
    dexec(cids["Loki-SecOps-Hub"], "killall -9 loki 2>/dev/null || true; rm -rf /tmp/loki && mkdir -p /tmp/loki/chunks /tmp/loki/rules")
    dexec(cids["Loki-SecOps-Hub"], "nohup /usr/local/bin/loki -config.file=/etc/loki-config.yaml >/tmp/loki.log 2>&1 </dev/null &")

    # Wait up to 35s for Loki /ready (exact "ready", past 15s ingester warmup)
    ready = False
    for _ in range(35):
        out = dexec(cids["Prod-App"], "curl -sS --max-time 2 http://172.16.69.10:3100/ready || true", check=False)
        if out.strip().lower() == "ready":
            ready = True
            break
        time.sleep(1.0)
    if not ready:
        log_tail = dexec(cids["Loki-SecOps-Hub"], "tail -n 30 /tmp/loki.log || true", check=False)
        raise RuntimeError(f"Loki failed to become ready. Log:\n{log_tail}")

    ver = dexec(cids["Loki-SecOps-Hub"], "/usr/local/bin/loki --version | head -n1")
    print(f"[setup] {ver} is READY at 172.16.69.10:3100 & air-gapped!")


if __name__ == "__main__":
    main()
