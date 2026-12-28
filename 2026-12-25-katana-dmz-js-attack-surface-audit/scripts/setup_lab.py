#!/usr/bin/env python3
"""Provision GNS3 nodes with ProjectDiscovery Katana v1.9.0, Edge-FRR router, and DMZ-Portal."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-katana-dmz-js-attack-surface-audit"
KATANA_VERSION = os.environ.get("KATANA_VERSION", "1.9.0")
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = BASE_DIR / "configs"


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_containers():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found; run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    return pid, {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed on {cid[:12]}:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.stdout.strip()


def dcp(local_path, cid, remote_path):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure L3 addressing across WAN (10.27.10.0/24) and DMZ (172.16.27.0/24)
    dexec(
        cids["Edge-FRR"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.27.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.27.1/24 dev eth1",
    )
    dexec(
        cids["DMZ-Portal"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.27.10/24 dev eth0; "
        "ip route replace default via 172.16.27.1",
    )
    dexec(
        cids["Recon-Katana"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.27.10.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true; "
        "ip route replace 172.16.27.0/24 via 10.27.10.1",
    )
    print("[1/4] Configured routed WAN (10.27.10.0/24) <-> Edge-FRR <-> DMZ (172.16.27.0/24)")

    # 2. Download Katana v1.9.0 static Linux binary on Recon-Katana via temporary OOB-NAT
    k_cid = cids["Recon-Katana"]
    has_k = dexec(k_cid, "test -x /usr/local/bin/katana && echo yes || echo no")
    if has_k != "yes":
        print(f"[2/4] Installing curl/unzip & downloading Katana v{KATANA_VERSION} via OOB-NAT...")
        dexec(
            k_cid,
            f"apk add --no-cache curl unzip ca-certificates >/dev/null && "
            f"mkdir -p /tmp/kdl && "
            f"curl -fsSL https://github.com/projectdiscovery/katana/releases/download/v{KATANA_VERSION}/katana_{KATANA_VERSION}_linux_amd64.zip -o /tmp/kdl/katana.zip && "
            f"unzip -oq /tmp/kdl/katana.zip -d /tmp/kdl && "
            f"mv /tmp/kdl/katana /usr/local/bin/katana && chmod +x /usr/local/bin/katana && rm -rf /tmp/kdl",
        )
    print("[2/4] Katana ready:", dexec(k_cid, "/usr/local/bin/katana -version 2>&1 | head -n 2"))

    # Bring down temporary OOB-NAT link so crawling runs 100% air-gapped!
    dexec(k_cid, "ip link set eth1 down; ip route replace default via 10.27.10.1")

    # 3. Deploy DMZ-Portal in initial 'vulnerable' mode on 172.16.27.10:8080
    dmz_cid = cids["DMZ-Portal"]
    dcp(CFG_DIR / "dmz_portal.py", dmz_cid, "/usr/local/bin/dmz_portal.py")
    dexec(dmz_cid, "killall python3 2>/dev/null || true")
    dstart(dmz_cid, "PORTAL_MODE=vulnerable python3 /usr/local/bin/dmz_portal.py >/tmp/dmz_portal.log 2>&1")
    time.sleep(2)
    print("[3/4] DMZ-Portal started in vulnerable mode on 172.16.27.10:8080")

    # 4. Verify baseline routed HTTP reachability
    health = dexec(k_cid, "curl -fsS http://172.16.27.10:8080/health")
    print("[4/4] Baseline routed DMZ check:", health)


if __name__ == "__main__":
    main()
