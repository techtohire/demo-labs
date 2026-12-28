#!/usr/bin/env python3
"""Provision GNS3 nodes with ntfy v2.39.0, deny-all RBAC ACLs, write-only sensor tokens, Edge & DMZ sensors."""
import json
import os
import pathlib
import re
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-ntfy-airgapped-secops-alert-bus"
NTFY_VERSION = os.environ.get("NTFY_VERSION", "2.39.0")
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


def extract_token(text):
    m = re.search(r"(tk_[a-zA-Z0-9]+)", text)
    if not m:
        raise RuntimeError(f"Failed to parse ntfy token from: {text}")
    return m.group(1)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure 3-zone L3 addressing
    dexec(
        cids["WAN-Attacker"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.28.10.10/24 dev eth0; "
        "ip route replace default via 10.28.10.1",
    )
    dexec(
        cids["Edge-FRR"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.28.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.28.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.28.30.1/24 dev eth2",
    )
    dexec(
        cids["DMZ-Web-App"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.28.10/24 dev eth0; "
        "ip route replace default via 172.16.28.1",
    )
    dexec(
        cids["SecOps-Ntfy"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.28.30.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true; "
        "ip route replace 10.28.10.0/24 via 10.28.30.1; "
        "ip route replace 172.16.28.0/24 via 10.28.30.1",
    )
    print("[1/5] Configured L3 addressing: WAN (10.28.10.0/24), DMZ (172.16.28.0/24), SecOps (10.28.30.0/24)")

    # 2. Download static Go ntfy v2.39.0 binary via OOB-NAT
    n_cid = cids["SecOps-Ntfy"]
    has_n = dexec(n_cid, "test -x /usr/local/bin/ntfy && echo yes || echo no")
    if has_n != "yes":
        print(f"[2/5] Installing curl & downloading ntfy v{NTFY_VERSION} via OOB-NAT...")
        dexec(
            n_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /etc/ntfy /var/lib/ntfy /tmp/ndl && "
            f"curl -fsSL https://github.com/binwiederhier/ntfy/releases/download/v{NTFY_VERSION}/ntfy_{NTFY_VERSION}_linux_amd64.tar.gz "
            f"| tar -xz -C /tmp/ndl && "
            f"mv /tmp/ndl/ntfy_{NTFY_VERSION}_linux_amd64/ntfy /usr/local/bin/ntfy && chmod +x /usr/local/bin/ntfy && rm -rf /tmp/ndl",
        )
    else:
        dexec(n_cid, "mkdir -p /etc/ntfy /var/lib/ntfy")
    print("[2/5] ntfy binary ready:", dexec(n_cid, "/usr/local/bin/ntfy --version 2>&1 | head -n 1"))

    # Bring down temporary OOB-NAT immediately so SecOps runs 100% air-gapped!
    dexec(n_cid, "ip link set eth1 down; ip route replace default via 10.28.30.1")

    # 3. Deploy server.yml, reset SQLite DBs, start ntfy server, then provision least-privilege RBAC users/ACLs/tokens!
    dcp(CFG_DIR / "server.yml", n_cid, "/etc/ntfy/server.yml")
    dexec(n_cid, "(killall ntfy 2>/dev/null || true); rm -f /var/lib/ntfy/*.db* /tmp/ntfy.log")
    dstart(n_cid, "/usr/local/bin/ntfy serve --config=/etc/ntfy/server.yml >/tmp/ntfy.log 2>&1")
    time.sleep(2.5)
    dexec(
        n_cid,
        "NTFY_PASSWORD='LabSensorPass2026!' /usr/local/bin/ntfy user add dmz-waf-sensor && "
        "NTFY_PASSWORD='LabSensorPass2026!' /usr/local/bin/ntfy user add edge-fw-sensor && "
        "NTFY_PASSWORD='LabSocPass2026!'    /usr/local/bin/ntfy user add soc-analyst && "
        "/usr/local/bin/ntfy access dmz-waf-sensor soc-alerts write-only && "
        "/usr/local/bin/ntfy access edge-fw-sensor soc-alerts write-only && "
        "/usr/local/bin/ntfy access soc-analyst    soc-alerts read-only",
    )
    dmz_tok = extract_token(dexec(n_cid, "/usr/local/bin/ntfy token add dmz-waf-sensor"))
    edge_tok = extract_token(dexec(n_cid, "/usr/local/bin/ntfy token add edge-fw-sensor"))
    soc_tok = extract_token(dexec(n_cid, "/usr/local/bin/ntfy token add soc-analyst"))
    tokens = {"dmz_token": dmz_tok, "edge_token": edge_tok, "soc_token": soc_tok}
    dexec(n_cid, f"cat <<'EOF' > /tmp/ntfy-tokens.json\n{json.dumps(tokens)}\nEOF")
    print("[3/5] ntfy v2.39.0 running with deny-all RBAC & least-privilege write-only/read-only tokens!")

    # 4. Deploy Edge-FRR firewall policy + edge_sensor.py (write-only token!)
    edge_cid = cids["Edge-FRR"]
    dcp(CFG_DIR / "edge-frr-fw.sh", edge_cid, "/usr/local/bin/edge-frr-fw.sh")
    dcp(CFG_DIR / "edge_sensor.py", edge_cid, "/usr/local/bin/edge_sensor.py")
    dexec(edge_cid, "chmod +x /usr/local/bin/edge-frr-fw.sh && /usr/local/bin/edge-frr-fw.sh && (killall python3 2>/dev/null || true)")
    dstart(edge_cid, f"NTFY_EDGE_TOKEN={edge_tok} python3 /usr/local/bin/edge_sensor.py >/tmp/edge_sensor.log 2>&1")
    print("[4/5] Edge-FRR iptables-nft scan guard & write-only ntfy sensor started")

    # 5. Deploy DMZ-Web-App (write-only token!)
    dmz_cid = cids["DMZ-Web-App"]
    dcp(CFG_DIR / "dmz_web_app.py", dmz_cid, "/usr/local/bin/dmz_web_app.py")
    dexec(dmz_cid, "killall python3 2>/dev/null || true")
    dstart(dmz_cid, f"NTFY_DMZ_TOKEN={dmz_tok} python3 /usr/local/bin/dmz_web_app.py >/tmp/dmz_web_app.log 2>&1")
    time.sleep(2)
    print("[5/5] DMZ-Web-App with write-only ntfy alert dispatch started on 172.16.28.10:8080!")


if __name__ == "__main__":
    main()
