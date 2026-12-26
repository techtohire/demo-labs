#!/usr/bin/env python3
"""
Bootstraps PyInfra on PyInfra-Ctrl and OpenSSH + FRR bgpd on all 3 BGP routers,
generates an Ed25519 SSH keypair for passwordless OOB automation, shuts down all
OOB-NAT links cleanly, and copies PyInfra inventory/templates onto PyInfra-Ctrl.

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
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-pyinfra-multirouter-ebgp-automation")
ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"

ROUTERS = [
    ("AS65401-Edge", "10.140.99.11/24"),
    ("AS65402-Core", "10.140.99.12/24"),
    ("AS65403-Branch", "10.140.99.13/24"),
]


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def get_project_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\nSTDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def main():
    pid, nodes = get_project_nodes()
    print(f"[INFO] Deploying PyInfra 3-AS eBGP lab on project {PROJECT_NAME} ({pid})", flush=True)

    # 1. Install PyInfra + OpenSSH client + tcpdump on PyInfra-Ctrl via OOB eth1, then shut down eth1
    print("[1/4] Installing PyInfra, OpenSSH client & tcpdump on PyInfra-Ctrl ...", flush=True)
    ctrl = nodes["PyInfra-Ctrl"]
    dexec(ctrl, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache python3 py3-pip py3-cryptography py3-bcrypt py3-pynacl openssh-client tcpdump gcc musl-dev python3-dev libffi-dev
        if [ ! -x /opt/pyinfra-venv/bin/pyinfra ]; then
            python3 -m venv --system-site-packages /opt/pyinfra-venv
            /opt/pyinfra-venv/bin/pip install --no-cache-dir --quiet pyinfra
        fi
        mkdir -p /root/.ssh /opt/pyinfra-lab
        chmod 700 /root/.ssh
        [ -f /root/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519 >/dev/null
        cat > /root/.ssh/config <<'EOF'
Host 10.140.99.*
    User root
    IdentityFile /root/.ssh/id_ed25519
    StrictHostKeyChecking no
    UserKnownHostsFile /dev/null
EOF
        chmod 600 /root/.ssh/config
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.140.99.10/24 dev eth0
    """)
    pub_key = dexec(ctrl, "cat /root/.ssh/id_ed25519.pub").strip()
    pyver = dexec(ctrl, "/opt/pyinfra-venv/bin/pyinfra --version").strip()
    print(f"  [OK] {pyver}", flush=True)

    # Copy PyInfra inventory, Jinja2 FRR template, and deploy script to PyInfra-Ctrl
    for fn in ("inventory.py", "frr.conf.j2", "deploy_ebgp.py"):
        dexec(ctrl, f"cat > /opt/pyinfra-lab/{fn}", input_bytes=(CONFIGS / fn).read_bytes())

    # 2. Install OpenSSH server + python3 + enable bgpd on all 3 FRR routers via OOB eth3, then restart via GNS3 API
    print("[2/4] Bootstrapping OpenSSH + FRR bgpd on AS65401-Edge, AS65402-Core & AS65403-Branch ...", flush=True)
    for rname, mgmt_cidr in ROUTERS:
        rnode = nodes[rname]
        dexec(rnode, f"""
            set -e
            ip route del default 2>/dev/null || true
            ip link set eth3 up
            udhcpc -i eth3 -n -q -t 8 || true
            apk add --no-cache openssh-server openssh-sftp-server python3
            ssh-keygen -A >/dev/null 2>&1
            sed -i 's/^#PermitRootLogin.*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config
            sed -i 's/^PermitRootLogin.*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config
            grep -q '^PermitRootLogin' /etc/ssh/sshd_config || echo 'PermitRootLogin prohibit-password' >> /etc/ssh/sshd_config
            sed -i 's|^#*Subsystem.*sftp.*|Subsystem sftp internal-sftp|' /etc/ssh/sshd_config
            grep -q '^Subsystem sftp' /etc/ssh/sshd_config || echo 'Subsystem sftp internal-sftp' >> /etc/ssh/sshd_config
            echo 'PubkeyAuthentication yes' >> /etc/ssh/sshd_config
            mkdir -p /root/.ssh
            chmod 700 /root/.ssh
            printf '%s\\n' '{pub_key}' > /root/.ssh/authorized_keys
            chmod 600 /root/.ssh/authorized_keys
            # Unlock root account for SSH key login on Alpine
            passwd -u root 2>/dev/null || sed -i 's/^root:!/root:*/' /etc/shadow
            sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons
            touch /etc/frr/vtysh.conf
        """)
        # Restart via GNS3 API so FRR starts bgpd cleanly
        api("POST", f"/projects/{pid}/nodes/{rnode['node_id']}/stop", {})
        time.sleep(1.5)
        api("POST", f"/projects/{pid}/nodes/{rnode['node_id']}/start", {})
        time.sleep(3)

    # Refresh node container IDs after restart, bring DOWN OOB eth3, configure OOB eth1, start sshd
    print("[3/4] Configuring OOB management 10.140.99.0/24, disabling OOB-NAT eth3 & starting sshd ...", flush=True)
    _, nodes = get_project_nodes()
    for rname, mgmt_cidr in ROUTERS:
        rnode = nodes[rname]
        dexec(rnode, f"""
            set -e
            ip addr flush dev eth3 || true
            ip link set eth3 down || true
            for iface in eth0 eth1 eth2; do
                ip link set "$iface" up || true
            done
            ip addr flush dev eth1 || true
            ip addr add {mgmt_cidr} dev eth1
            /usr/sbin/sshd
        """)

    # 4. Verify SSH connectivity from PyInfra-Ctrl to all 3 routers
    print("[4/4] Verifying passwordless SSH from PyInfra-Ctrl to all 3 routers ...", flush=True)
    for rname, mgmt_cidr in ROUTERS:
        ip = mgmt_cidr.split("/")[0]
        out = dexec(nodes["PyInfra-Ctrl"], f"ssh {ip} 'hostname && vtysh -c \"show daemons\"'")
        print(f"  [{rname} @ {ip}] {out.strip().splitlines()[0]} | daemons: {out.strip().splitlines()[-1]}", flush=True)

    print("[OK] Bootstrap complete! Run python3 scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
