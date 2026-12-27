#!/usr/bin/env python3
"""Provision live GNS3 nodes with OAuth2-Proxy v7.15.6, RS256 OIDC IdP, Edge-FRR Zero-Trust ACL, and Admin App."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-oauth2-proxy-zero-trust-oidc-gateway"
OAUTH2_PROXY_VERSION = os.environ.get("OAUTH2_PROXY_VERSION", "v7.15.6")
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

    # 1. Configure L3 addressing & routing across all 4 nodes
    dexec(
        cids["WAN-Client"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.250.10.10/24 dev eth0; "
        "ip route replace default via 10.250.10.1",
    )
    dexec(
        cids["Edge-FRR"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.250.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.250.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.250.30.1/24 dev eth2",
    )
    dexec(
        cids["Internal-App-IdP"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.250.30.10/24 dev eth0; "
        "ip route replace default via 10.250.30.1",
    )
    dexec(
        cids["OAuth2-Proxy-GW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.250.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true; "
        "ip route replace 10.250.10.0/24 via 172.16.250.1; "
        "ip route replace 10.250.30.0/24 via 172.16.250.1",
    )
    print("[1/5] Configured L3 addressing: WAN (10.250.10.0/24), DMZ (172.16.250.0/24), Internal (10.250.30.0/24)")

    # 2. Download oauth2-proxy v7.15.6 binary on OAuth2-Proxy-GW (via temporary OOB-NAT)
    gw_cid = cids["OAuth2-Proxy-GW"]
    has_bin = dexec(gw_cid, "test -x /usr/local/bin/oauth2-proxy && echo yes || echo no")
    if has_bin != "yes":
        print(f"[2/5] Installing curl & downloading oauth2-proxy {OAUTH2_PROXY_VERSION} via OOB-NAT...")
        dexec(
            gw_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /etc/oauth2-proxy /tmp/o2dl && "
            f"curl -fsSL https://github.com/oauth2-proxy/oauth2-proxy/releases/download/{OAUTH2_PROXY_VERSION}/oauth2-proxy-{OAUTH2_PROXY_VERSION}.linux-amd64.tar.gz "
            f"| tar -xz -C /tmp/o2dl && "
            f"mv /tmp/o2dl/oauth2-proxy-{OAUTH2_PROXY_VERSION}.linux-amd64/oauth2-proxy /usr/local/bin/oauth2-proxy && "
            f"chmod +x /usr/local/bin/oauth2-proxy && rm -rf /tmp/o2dl",
        )
    else:
        dexec(gw_cid, "mkdir -p /etc/oauth2-proxy")
    print("[2/5] OAuth2-Proxy binary ready:", dexec(gw_cid, "/usr/local/bin/oauth2-proxy --version"))

    # Disable temporary OOB-NAT link so tests run 100% air-gapped!
    dexec(gw_cid, "ip link set eth1 down; ip route replace default via 172.16.250.1")

    # 3. Deploy Edge-FRR Zero-Trust perimeter ACL (blocks direct WAN -> Internal App :8080!)
    edge_cid = cids["Edge-FRR"]
    dcp(CFG_DIR / "edge-frr-zt-acl.sh", edge_cid, "/usr/local/bin/edge-frr-zt-acl.sh")
    dexec(edge_cid, "chmod +x /usr/local/bin/edge-frr-zt-acl.sh && /usr/local/bin/edge-frr-zt-acl.sh")
    print("[3/5] Edge-FRR iptables-nft Zero-Trust perimeter ACL applied")

    # 4. Deploy OIDC RS256 IdP (:5556) & Protected Internal Admin App (:8080) on Internal-App-IdP
    app_cid = cids["Internal-App-IdP"]
    dcp(CFG_DIR / "oidc_idp.py", app_cid, "/usr/local/bin/oidc_idp.py")
    dcp(CFG_DIR / "internal_admin_app.py", app_cid, "/usr/local/bin/internal_admin_app.py")
    dexec(app_cid, "killall python3 2>/dev/null || true")
    dstart(app_cid, "python3 /usr/local/bin/oidc_idp.py >/tmp/oidc_idp.log 2>&1")
    dstart(app_cid, "python3 /usr/local/bin/internal_admin_app.py >/tmp/internal_admin_app.log 2>&1")
    time.sleep(2)
    print("[4/5] OIDC RS256 IdP (:5556) & Internal-Admin-App (:8080) running on 10.250.30.10")

    # 5. Start OAuth2-Proxy v7.15.6 on OAuth2-Proxy-GW (172.16.250.10:4180)
    dcp(CFG_DIR / "oauth2-proxy.cfg", gw_cid, "/etc/oauth2-proxy/oauth2-proxy.cfg")
    dexec(gw_cid, "(killall oauth2-proxy 2>/dev/null || true); rm -f /tmp/oauth2-proxy.log")
    dstart(gw_cid, "/usr/local/bin/oauth2-proxy --config=/etc/oauth2-proxy/oauth2-proxy.cfg >/tmp/oauth2-proxy.log 2>&1")
    time.sleep(3)
    print("[5/5] OAuth2-Proxy v7.15.6 started on 172.16.250.10:4180!")


if __name__ == "__main__":
    main()
