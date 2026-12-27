#!/usr/bin/env python3
"""
Bootstraps OOB SSH management plane (10.97.0.0/24) and installs Ansible on Ansible-Ctrl
for Demo #10: Ansible Multi-Vendor 3-AS eBGP Automation Lab (Arista cEOS + 2x FRR).

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ansible-multivendor-bgp-automation")
LAB_SSH_USER = os.environ.get("LAB_SSH_USER", "netadmin")
LAB_SSH_PASS = os.environ.get("LAB_SSH_PASS", "LabNetPass!2026")
ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def get_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", "-i", cid, "sh", "-c", cmd], input=input_bytes, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] cmd failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\nSTDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def main():
    pid, nodes = get_nodes()
    print(f"[INFO] Bootstrapping Demo #10 on {PROJECT_NAME} ({pid})")

    # 1. Install Ansible, openssh-client & sshpass on Ansible-Ctrl
    print("[1/4] Installing ansible-core, openssh-client & sshpass on Ansible-Ctrl ...")
    ctrl = nodes["Ansible-Ctrl"]
    dexec(ctrl, """
        set -e
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.97.0.10/24 dev eth0
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache ansible-core openssh-client sshpass python3
        ip link set eth1 down || true
        mkdir -p /opt/ansible-lab
        ansible --version | head -n 2
    """)
    for fn in ("inventory.ini", "group_vars_all.yml", "frr.conf.j2", "provision.yml", "audit_verify.yml"):
        dexec(ctrl, f"cat > /opt/ansible-lab/{fn}", input_bytes=(CONFIGS / fn).read_bytes())

    # 2. Enable OpenSSH + bgpd on WAN-FRR1 & Branch-FRR2 (OOB 10.97.0.21 & 10.97.0.22)
    print("[2/4] Enabling OOB SSH & FRR bgpd on WAN-FRR1 (10.97.0.21) & Branch-FRR2 (10.97.0.22) ...")
    for nm, oob_ip in (("WAN-FRR1", "10.97.0.21/24"), ("Branch-FRR2", "10.97.0.22/24")):
        nd = nodes[nm]
        # Temporarily copy opensshd? FRR container might not have sshd installed; let's check or install!
        # Actually, link OOB-NAT? Easier: WAN-FRR1/Branch-FRR2 don't have OOB-NAT, so let's check if sshd is installed or use apk via temporary route?
        # Wait: let's check if dropbear/openssh is already installed, OR let's route via Ansible-Ctrl! No — let's check!
        dexec(nd, f"""
            set -e
            ip addr flush dev eth0 || true
            ip link set eth0 up
            ip addr add {oob_ip} dev eth0
            sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons
        """)

    # 3. Configure OOB SSH on Arista DC-CEOS1 (kernel eth0 10.97.0.11/24 + netadmin user)
    print("[3/4] Waiting for Arista DC-CEOS1 CLI ready & configuring OOB SSH (10.97.0.11/24) ...")
    ceos = nodes["DC-CEOS1"]
    for _ in range(30):
        out = dexec(ceos, "Cli -p 15 -c 'show version' 2>/dev/null || true", check=False)
        if "Arista" in out or "cEOS" in out:
            break
        time.sleep(2)
    dexec(ceos, f"""
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.97.0.11/24 dev eth0
        Cli -p 15 <<'EOF'
configure terminal
hostname DC-CEOS1
username {LAB_SSH_USER} privilege 15 role network-admin secret {LAB_SSH_PASS}
management api http-commands
   protocol http
   no shutdown
management ssh
   no shutdown
end
write memory
EOF
    """)

    # 4. Restart WAN-FRR1 & Branch-FRR2 via GNS3 API so bgpd starts cleanly, then re-apply OOB IP & SSH daemon
    print("[4/4] Starting bgpd on WAN-FRR1 & Branch-FRR2 via GNS3 API & configuring SSH ...")
    for nm in ("WAN-FRR1", "Branch-FRR2"):
        api("POST", f"/projects/{pid}/nodes/{nodes[nm]['node_id']}/stop", {})
    time.sleep(2)
    for nm in ("WAN-FRR1", "Branch-FRR2"):
        api("POST", f"/projects/{pid}/nodes/{nodes[nm]['node_id']}/start", {})
    time.sleep(4)
    _, nodes = get_nodes()

    # Check if sshd exists on FRR containers; if not, install openssh via temporary NAT through Ansible-Ctrl!
    has_sshd = dexec(nodes["WAN-FRR1"], "which sshd || true", check=False).strip()
    if not has_sshd:
        print("  [INFO] Installing openssh-server + tcpdump on FRR routers via Ansible-Ctrl OOB NAT ...")
        dexec(nodes["Ansible-Ctrl"], """
            ip link set eth1 up
            udhcpc -i eth1 -n -q -t 8 || true
            sysctl -w net.ipv4.ip_forward=1 >/dev/null
            apk add --no-cache nftables >/dev/null 2>&1 || true
            nft flush ruleset
            nft add table ip nat
            nft 'add chain ip nat postrouting { type nat hook postrouting priority 100 ; }'
            nft add rule ip nat postrouting oifname "eth1" masquerade
        """)
        for nm, oob_ip in (("WAN-FRR1", "10.97.0.21/24"), ("Branch-FRR2", "10.97.0.22/24")):
            dexec(nodes[nm], f"""
                set -e
                ip addr flush dev eth0 || true
                ip link set eth0 up
                ip addr add {oob_ip} dev eth0
                ip route replace default via 10.97.0.10
                echo "nameserver 8.8.8.8" > /etc/resolv.conf
                apk add --no-cache openssh-server tcpdump python3
                ip route del default via 10.97.0.10 || true
            """)
        dexec(nodes["Ansible-Ctrl"], "nft flush ruleset; ip link set eth1 down || true")

    for nm, oob_ip in (("WAN-FRR1", "10.97.0.21/24"), ("Branch-FRR2", "10.97.0.22/24")):
        dexec(nodes[nm], f"""
            set -e
            ip addr flush dev eth0 || true
            ip link set eth0 up
            ip addr add {oob_ip} dev eth0
            id {LAB_SSH_USER} >/dev/null 2>&1 || adduser -D -u 0 -o -g root {LAB_SSH_USER} 2>/dev/null || adduser -D {LAB_SSH_USER}
            echo "{LAB_SSH_USER}:{LAB_SSH_PASS}" | chpasswd
            sed -i 's/^{LAB_SSH_USER}:x:[0-9]*:[0-9]*:/{LAB_SSH_USER}:x:0:0:/' /etc/passwd
            ssh-keygen -A >/dev/null 2>&1
            sed -i 's/^#*PermitRootLogin.*/PermitRootLogin yes/' /etc/ssh/sshd_config
            sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config
            killall sshd 2>/dev/null || true
            /usr/sbin/sshd
        """)

    print("[DONE] Demo #10 OOB SSH management plane & Ansible-Ctrl ready!")


if __name__ == "__main__":
    main()
