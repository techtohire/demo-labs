#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Prometheus Pushgateway v1.11.4 & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-pushgateway-secops-batch-telemetry-pipeline")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"
PGW_VER = "1.11.4"
PGW_URL = f"https://github.com/prometheus/pushgateway/releases/download/v{PGW_VER}/pushgateway-{PGW_VER}.linux-amd64.tar.gz"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stdout}\n{res.stderr}")
    return (res.stdout + res.stderr).strip()


def wait_container(cid: str):
    for _ in range(30):
        if subprocess.run(["docker", "exec", cid, "true"], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Container {cid} did not become ready")


def provision_pkgs(cid: str, oob_if: str, sentinel: str, pkgs: str):
    if subprocess.run(["docker", "exec", cid, "sh", "-c", f"command -v {sentinel} >/dev/null 2>&1"]).returncode == 0:
        return
    dexec(
        cid,
        f"ip route flush default || true; ip link set {oob_if} up && udhcpc -q -n -i {oob_if} && "
        f"apk add --no-cache {pkgs}",
    )


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found — run scripts/build_gns3_lab.py first!")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    print(f"[setup] Starting nodes in {PROJECT_NAME}...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = api("GET", f"/v2/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}
    for name in ("SecOps-Batch-Runner", "WAN-Untrusted", "Edge-FRR-FW", "SOC-Pushgateway"):
        wait_container(cids[name])

    runner = cids["SecOps-Batch-Runner"]
    wan = cids["WAN-Untrusted"]
    fw = cids["Edge-FRR-FW"]
    pgw = cids["SOC-Pushgateway"]

    print("[setup] Provisioning curl on SecOps-Batch-Runner & WAN-Untrusted, tcpdump on Edge-FRR-FW...")
    provision_pkgs(runner, "eth1", "curl", "curl bash")
    provision_pkgs(wan, "eth1", "curl", "curl")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print(f"[setup] Provisioning Prometheus Pushgateway v{PGW_VER} on SOC-Pushgateway via temporary OOB eth1...")
    if subprocess.run(["docker", "exec", pgw, "test", "-x", "/usr/local/bin/pushgateway"]).returncode != 0:
        dexec(
            pgw,
            f"ip route flush default || true; ip link set eth1 up && udhcpc -q -n -i eth1 && "
            f"apk add --no-cache curl tar && "
            f"curl -fsSL {PGW_URL} -o /tmp/pgw.tgz && "
            f"tar -xzf /tmp/pgw.tgz -C /tmp && "
            f"mv /tmp/pushgateway-{PGW_VER}.linux-amd64/pushgateway /usr/local/bin/pushgateway && "
            f"chmod +x /usr/local/bin/pushgateway && rm -rf /tmp/pgw.tgz /tmp/pushgateway-*",
        )

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((runner, "eth1"), (wan, "eth1"), (fw, "eth3"), (pgw, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(runner, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.57.10.10/24 dev eth0 && ip route replace default via 10.57.10.1")
    dexec(wan, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.57.30.10/24 dev eth0 && ip route replace default via 10.57.30.1")
    dexec(pgw, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.57.10/24 dev eth0 && ip route replace default via 172.16.57.1")

    # Edge-FRR-FW: Allow ONLY SecOps-Batch-Runner (10.57.10.0/24) -> SOC-Pushgateway (:9091); DROP WAN-Untrusted -> :9091!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.57.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.57.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.57.30.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.57.30.0/24 -d 172.16.57.10 -p tcp --dport 9091 -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.57.10.0/24 -d 172.16.57.10 -p tcp --dport 9091 -j ACCEPT",
    )

    subprocess.run(["docker", "cp", str(CFG_DIR / "push_cis_audit.sh"), f"{runner}:/usr/local/bin/push_cis_audit.sh"], check=True)
    dexec(runner, "chmod +x /usr/local/bin/push_cis_audit.sh")
    dexec(
        pgw,
        "kill $(pidof pushgateway) 2>/dev/null || true; sleep 0.3; rm -f /var/lib/pgw.db; "
        "nohup /usr/local/bin/pushgateway --web.listen-address=:9091 --persistence.file=/var/lib/pgw.db >/var/log/pushgateway.log 2>&1 &",
    )
    time.sleep(1.5)
    print(f"[setup] Prometheus Pushgateway v{PGW_VER} (:9091) ready in air-gapped 3-zone SecOps lab!")


if __name__ == "__main__":
    main()
