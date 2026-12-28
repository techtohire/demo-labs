#!/usr/bin/env python3
"""Provision GNS3 nodes with OpenTofu v1.13.13, FRR bgpd routers (AS 65301 & AS 65302), and REST API agents."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-opentofu-declarative-ebgp-iac-drift"
TOFU_VERSION = os.environ.get("TOFU_VERSION", "1.13.13")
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

    # 1. Configure Management plane (10.30.10.0/24), eBGP transit (192.168.30.0/30) & Loopbacks
    dexec(
        cids["IaC-OpenTofu"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.30.10.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["FRR-Router-A"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.30.10.11/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 192.168.30.1/30 dev eth1; "
        "ip addr replace 10.30.101.1/32 dev lo",
    )
    dexec(
        cids["FRR-Router-B"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.30.10.12/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 192.168.30.2/30 dev eth1; "
        "ip addr replace 10.30.102.1/32 dev lo",
    )
    print("[1/5] Configured Mgmt (10.30.10.0/24), Transit (192.168.30.0/30) & Loopbacks (.101.1 / .102.1)")

    # 2. Download OpenTofu v1.13.13 binary via OOB-NAT
    tofu_cid = cids["IaC-OpenTofu"]
    has_tofu = dexec(tofu_cid, "test -x /usr/local/bin/tofu && echo yes || echo no")
    if has_tofu != "yes":
        print(f"[2/5] Installing curl & downloading OpenTofu v{TOFU_VERSION} via OOB-NAT...")
        dexec(
            tofu_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /opt/tofu-ebgp /tmp/tdl && "
            f"curl -fsSL https://github.com/opentofu/opentofu/releases/download/v{TOFU_VERSION}/tofu_{TOFU_VERSION}_linux_amd64.tar.gz "
            f"| tar -xz -C /tmp/tdl && "
            f"mv /tmp/tdl/tofu /usr/local/bin/tofu && chmod +x /usr/local/bin/tofu && rm -rf /tmp/tdl",
        )
    else:
        dexec(tofu_cid, "mkdir -p /opt/tofu-ebgp")
    print("[2/5] OpenTofu ready:", dexec(tofu_cid, "/usr/local/bin/tofu version | head -n 1"))

    # Disable temporary OOB-NAT immediately so IaC runs 100% air-gapped!
    dexec(tofu_cid, "ip link set eth1 down")

    # 3. Ensure FRR daemons (zebra + bgpd) are up and start REST API agents on FRR-Router-A & FRR-Router-B
    for rname in ("FRR-Router-A", "FRR-Router-B"):
        rcid = cids[rname]
        dcp(CFG_DIR / "frr_netconf_api.py", rcid, "/usr/local/bin/frr_netconf_api.py")
        dexec(
            rcid,
            "pgrep -x bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1; "
            "(killall python3 2>/dev/null || true)",
        )
        dstart(rcid, "python3 /usr/local/bin/frr_netconf_api.py >/tmp/frr_api.log 2>&1")
    time.sleep(2)
    print("[3/5] FRR bgpd & declarative REST API agents (:8400) started on FRR-Router-A & FRR-Router-B")

    # 4. Copy OpenTofu HCL project onto IaC-OpenTofu & reset state for clean run
    dexec(tofu_cid, "rm -rf /opt/tofu-ebgp/* /opt/tofu-ebgp/.terraform*")
    dcp(CFG_DIR / "main.tf", tofu_cid, "/opt/tofu-ebgp/main.tf")
    dexec(tofu_cid, "cd /opt/tofu-ebgp && /usr/local/bin/tofu init -input=false >/dev/null")
    print("[4/5] OpenTofu workspace initialized cleanly (air-gapped built-in terraform_data)")

    # 5. Verify management API reachability
    ha = dexec(tofu_cid, "curl -fsS http://10.30.10.11:8400/health")
    hb = dexec(tofu_cid, "curl -fsS http://10.30.10.12:8400/health")
    print(f"[5/5] Management APIs healthy: Router-A={ha} | Router-B={hb}")


if __name__ == "__main__":
    main()
