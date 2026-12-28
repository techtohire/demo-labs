#!/usr/bin/env python3
"""Provision GNS3 nodes with HAProxy, Edge-FRR-FW isolation, and dual Backend-A/Backend-B HTTP apps."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-haproxy-stick-table-ddos-acl-failover"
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

    # 1. Configure 4 routed subnets across Edge-FRR-FW (block direct Client -> Backend-A/B bypass!)
    dexec(
        cids["Edge-FRR-FW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.37.30.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.37.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.37.20.1/24 dev eth2; "
        "ip addr flush dev eth3; ip link set eth3 up; ip addr add 10.37.21.1/24 dev eth3; "
        "iptables-nft -F FORWARD; iptables-nft -P FORWARD ACCEPT; "
        "iptables-nft -A FORWARD -s 10.37.30.0/24 -d 10.37.20.0/24 -p tcp -j DROP; "
        "iptables-nft -A FORWARD -s 10.37.30.0/24 -d 10.37.21.0/24 -p tcp -j DROP",
    )
    # Give Client-Attacker BOTH attacker IP (.10) and benign user IP (.20) to prove surgical per-IP rate limiting!
    dexec(
        cids["Client-Attacker"],
        "ip addr flush dev eth0; ip link set eth0 up; "
        "ip addr add 10.37.30.10/24 dev eth0; "
        "ip addr add 10.37.30.20/24 dev eth0; "
        "ip route replace 172.16.37.0/24 via 10.37.30.1; "
        "ip route replace 10.37.20.0/24 via 10.37.30.1; "
        "ip route replace 10.37.21.0/24 via 10.37.30.1",
    )
    dexec(
        cids["HAProxy-Edge"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.37.10/24 dev eth0; "
        "ip route replace 10.37.30.0/24 via 172.16.37.1; "
        "ip route replace 10.37.20.0/24 via 172.16.37.1; "
        "ip route replace 10.37.21.0/24 via 172.16.37.1; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["Backend-A"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.37.20.10/24 dev eth0; "
        "ip route replace default via 10.37.20.1",
    )
    dexec(
        cids["Backend-B"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.37.21.10/24 dev eth0; "
        "ip route replace default via 10.37.21.1",
    )
    print("[1/5] Configured 4-zone L3 routing & blocked direct Client -> Backend-A/B bypasses")

    # 2. Install HAProxy + socat/curl on HAProxy-Edge via OOB-NAT
    hap_cid = cids["HAProxy-Edge"]
    has_hap = dexec(hap_cid, "which haproxy >/dev/null 2>&1 && echo yes || echo no")
    if has_hap != "yes":
        print("[2/5] Installing haproxy, curl & socat via OOB-NAT...")
        dexec(hap_cid, "apk add --no-cache haproxy curl socat >/dev/null")

    # Shut down temporary OOB-NAT immediately so HAProxy runs 100% air-gapped!
    dexec(hap_cid, "ip link set eth1 down")

    # 3. Deploy Backend-A & Backend-B apps (:8080)
    for node_name, label in (("Backend-A", "backend-a"), ("Backend-B", "backend-b")):
        cid = cids[node_name]
        dcp(CFG_DIR / "backend_app.py", cid, "/usr/local/bin/backend_app.py")
        dexec(cid, "killall python3 2>/dev/null || true")
        dstart(cid, f"python3 /usr/local/bin/backend_app.py {label} >/tmp/app.log 2>&1")

    # 4. Deploy haproxy.cfg, validate syntax, and start HAProxy cleanly
    dexec(hap_cid, "mkdir -p /etc/haproxy /var/run")
    dcp(CFG_DIR / "haproxy.cfg", hap_cid, "/etc/haproxy/haproxy.cfg")
    dexec(hap_cid, "haproxy -c -f /etc/haproxy/haproxy.cfg")
    dexec(hap_cid, "killall haproxy 2>/dev/null || true")
    dexec(hap_cid, "haproxy -f /etc/haproxy/haproxy.cfg")
    time.sleep(2.5)

    ver = dexec(hap_cid, "haproxy -v | head -n 1")
    print(f"[2/5] HAProxy ready: {ver} | OOB-eth1=down")
    print("[3/5] Backend-A (10.37.20.10:8080) & Backend-B (10.37.21.10:8080) listening")
    smoke = dexec(
        cids["Client-Attacker"],
        "python3 -c 'import urllib.request; print(urllib.request.urlopen(\"http://172.16.37.10/\", timeout=3).read().decode())'",
    )
    print(f"[4/5] Smoke test through HAProxy-Edge: {smoke}")
    print("[5/5] Setup complete — ready for scripts/verify.py")


if __name__ == "__main__":
    main()
