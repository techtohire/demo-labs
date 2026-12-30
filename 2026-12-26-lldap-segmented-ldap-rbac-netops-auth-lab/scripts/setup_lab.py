#!/usr/bin/env python3
"""
Configures interfaces, iptables-nft Zero-Trust firewall, LLDAP v0.6.4 server,
and Core-NetOps-Gateway inside the running GNS3 Docker nodes.
"""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-lldap-segmented-ldap-rbac-netops-auth-lab"
DEMO_DIR = pathlib.Path(__file__).resolve().parent.parent
LLDAP_BIN_DIR = pathlib.Path(os.environ.get("LLDAP_BIN_DIR", "/tmp/ag_probe/lldap/amd64-lldap"))


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read())


def dexec(cid, cmd):
    return subprocess.check_output(["docker", "exec", cid, "sh", "-c", cmd], text=True, stderr=subprocess.STDOUT)


def dcp(src, cid, dst):
    subprocess.check_call(["docker", "cp", str(src), f"{cid}:{dst}"])


def main():
    projs = [p for p in api("/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise SystemExit(f"Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api(f"/v2/projects/{pid}/nodes") if n.get("properties", {}).get("container_id")}

    # 1. Edge-Firewall-FRR
    fw = nodes["Edge-Firewall-FRR"]
    dcp(DEMO_DIR / "configs/edge_firewall_policy.sh", fw, "/usr/local/bin/edge_firewall_policy.sh")
    dexec(fw, "chmod +x /usr/local/bin/edge_firewall_policy.sh && /usr/local/bin/edge_firewall_policy.sh")

    # 2. NetOps-Client
    cli = nodes["NetOps-Client"]
    dexec(cli, "ip addr flush dev eth0 || true; ip addr add 10.187.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.187.10.1")

    # 3. Core-NetOps-Gateway
    gw = nodes["Core-NetOps-Gateway"]
    dexec(gw, "ip addr flush dev eth0 || true; ip addr add 10.187.20.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.187.20.1")
    dcp(DEMO_DIR / "configs/netops_gateway.py", gw, "/usr/local/bin/netops_gateway.py")
    subprocess.run(["docker", "exec", gw, "pkill", "-f", "netops_gateway.py"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(["docker", "exec", "-d", gw, "sh", "-c", "python3 /usr/local/bin/netops_gateway.py >/var/log/netops_gateway.log 2>&1"])

    # 4. LLDAP-Server
    ldap = nodes["LLDAP-Server"]
    dexec(ldap, "ip addr flush dev eth0 || true; ip addr add 10.187.30.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.187.30.1; mkdir -p /etc/lldap /var/lib/lldap")
    dcp(LLDAP_BIN_DIR / "lldap", ldap, "/usr/local/bin/lldap")
    dcp(LLDAP_BIN_DIR / "lldap_set_password", ldap, "/usr/local/bin/lldap_set_password")
    dcp(DEMO_DIR / "configs/lldap_config.toml", ldap, "/etc/lldap/lldap_config.toml")
    dexec(ldap, "chmod +x /usr/local/bin/lldap /usr/local/bin/lldap_set_password; rm -f /var/lib/lldap/users.db*")
    subprocess.run(["docker", "exec", ldap, "pkill", "-x", "lldap"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(["docker", "exec", "-d", ldap, "sh", "-c", "/usr/local/bin/lldap run -c /etc/lldap/lldap_config.toml >/var/log/lldap.log 2>&1"])

    # Wait for LLDAP + Gateway to listen
    for _ in range(20):
        out = dexec(ldap, "/usr/local/bin/lldap healthcheck -c /etc/lldap/lldap_config.toml 2>&1 || true")
        if "Successful" in out or "succeeded" in out or "healthy" in out.lower() or dexec(gw, "python3 -c \"import socket; s=socket.create_connection(('10.187.30.10',3890),2); s.close(); print('OK')\" 2>/dev/null || true").strip() == "OK":
            break
        time.sleep(0.5)

    # Verify gateway health
    health = dexec(cli, "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://10.187.20.10:8080/health', timeout=5).read().decode())\"").strip()
    print("Setup complete. Gateway health:", health)


if __name__ == "__main__":
    main()
