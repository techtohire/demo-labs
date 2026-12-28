#!/usr/bin/env python3
"""Provision GNS3 nodes with ProjectDiscovery naabu v2.8.0 (musl), Edge-FRR-FW iptables-nft, DMZ & Internal-DB sockets."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-naabu-perimeter-port-exposure-audit"
NAABU_VERSION = os.environ.get("NAABU_VERSION", "2.8.0")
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

    # 1. Configure 3 routed subnets across Edge-FRR-FW
    dexec(
        cids["Edge-FRR-FW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.31.30.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.31.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.31.20.1/24 dev eth2",
    )
    dexec(
        cids["Sec-Auditor"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.31.30.10/24 dev eth0; "
        "ip route replace 172.16.31.0/24 via 10.31.30.1; "
        "ip route replace 10.31.20.0/24 via 10.31.30.1; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["DMZ-Web-App"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.31.10/24 dev eth0; "
        "ip route replace default via 172.16.31.1",
    )
    dexec(
        cids["Internal-DB"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.31.20.10/24 dev eth0; "
        "ip route replace default via 10.31.20.1",
    )
    print("[1/5] Configured 3-zone L3 routing: Audit (10.31.30.0/24), DMZ (172.16.31.0/24), Internal-DB (10.31.20.0/24)")

    # 2. Download official ProjectDiscovery naabu v2.8.0 (musl) onto Sec-Auditor via OOB-NAT
    aud_cid = cids["Sec-Auditor"]
    has_naabu = dexec(aud_cid, "test -x /usr/local/bin/naabu && echo yes || echo no")
    if has_naabu != "yes":
        print(f"[2/5] Installing curl/unzip & downloading naabu v{NAABU_VERSION} (musl) via OOB-NAT...")
        dexec(
            aud_cid,
            f"apk add --no-cache curl unzip ca-certificates >/dev/null && "
            f"mkdir -p /tmp/ndl /opt/naabu-audit && "
            f"curl -fsSL https://github.com/projectdiscovery/naabu/releases/download/v{NAABU_VERSION}/naabu_{NAABU_VERSION}_linux_amd64_musl.zip "
            f"-o /tmp/ndl/naabu.zip && unzip -oq /tmp/ndl/naabu.zip -d /tmp/ndl && "
            f"mv /tmp/ndl/naabu /usr/local/bin/naabu && chmod +x /usr/local/bin/naabu && rm -rf /tmp/ndl",
        )
    else:
        dexec(aud_cid, "mkdir -p /opt/naabu-audit")
    ver = dexec(aud_cid, "/usr/local/bin/naabu -version 2>&1 | head -n 2")
    print("[2/5] naabu ready:", ver.replace("\n", " | "))

    # Shut down temporary OOB-NAT immediately so all scanning is 100% air-gapped!
    dexec(aud_cid, "ip link set eth1 down")

    # 3. Deploy firewall policy script onto Edge-FRR-FW & start permissive Phase 1 baseline
    fw_cid = cids["Edge-FRR-FW"]
    dcp(CFG_DIR / "fw_policy.sh", fw_cid, "/usr/local/bin/fw_policy.sh")
    dexec(fw_cid, "chmod +x /usr/local/bin/fw_policy.sh && sh /usr/local/bin/fw_policy.sh permissive")
    print("[3/5] Edge-FRR-FW initialized in Phase 1 permissive mode")

    # 4. Deploy multi-port service simulators onto DMZ-Web-App (80,443,8080,6379) & Internal-DB (5432,9200)
    for node_name, role in (("DMZ-Web-App", "dmz"), ("Internal-DB", "db")):
        cid = cids[node_name]
        dcp(CFG_DIR / "service_sim.py", cid, "/usr/local/bin/service_sim.py")
        dexec(cid, "killall python3 2>/dev/null || true")
        dstart(cid, f"python3 /usr/local/bin/service_sim.py {role} >/tmp/svc.log 2>&1")
    time.sleep(1.5)
    print("[4/5] Listening services up: DMZ-Web-App (:80,:443,:8080,:6379) & Internal-DB (:5432,:9200)")

    # 5. Write naabu target list & confirm routed baseline reachability
    dexec(aud_cid, "printf '172.16.31.10\\n10.31.20.10\\n' > /opt/naabu-audit/targets.txt")
    ping_dmz = dexec(aud_cid, "ping -c 1 -W 2 172.16.31.10 >/dev/null && echo ok")
    ping_db = dexec(aud_cid, "ping -c 1 -W 2 10.31.20.10 >/dev/null && echo ok")
    print(f"[5/5] Routed L3 baseline reachability: DMZ={ping_dmz} | Internal-DB={ping_db}")


if __name__ == "__main__":
    main()
