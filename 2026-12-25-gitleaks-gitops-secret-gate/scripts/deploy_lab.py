#!/usr/bin/env python3
"""
Installs Gitleaks v8.30.1 + OpenSSH + bare Git repo with live pre-receive secret gate on Git-Server,
installs Git + SSH client + ED25519 keys on DevOps-Workstation, installs tcpdump on Core-FRR,
and shuts down all temporary OOB-NAT links cleanly.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-gitleaks-gitops-secret-gate")
GITLEAKS_VER = os.environ.get("GITLEAKS_VERSION", "8.30.1")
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


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", "-i", cid, "sh", "-c", cmd], input=input_bytes, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    dev, core, git_srv = nodes["DevOps-Workstation"], nodes["Core-FRR"], nodes["Git-Server"]

    # 1. Core-FRR routing + tcpdump, shut down OOB eth2
    dexec(core, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth2 up
        udhcpc -i eth2 -n -q -t 8 || true
        apk add --no-cache tcpdump
        ip addr flush dev eth2 || true
        ip link set eth2 down || true
    """)
    dexec(core, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "core-frr.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/start", {})
    time.sleep(3)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    core = nodes["Core-FRR"]
    dexec(core, "ip addr flush dev eth2 || true && ip link set eth2 down || true && sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. DevOps-Workstation: install git + openssh-client, mint ED25519 key, shut down OOB eth1
    dexec(dev, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache git openssh-client
        mkdir -p /root/.ssh
        [ -f /root/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N '' -f /root/.ssh/id_ed25519 >/dev/null
        printf 'Host 172.16.230.10\\n  StrictHostKeyChecking no\\n  UserKnownHostsFile /dev/null\\n' > /root/.ssh/config
        chmod 600 /root/.ssh/config
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.230.10.10/24 dev eth0
        ip route replace default via 10.230.10.1
    """)
    pub_key = dexec(dev, "cat /root/.ssh/id_ed25519.pub").encode()

    # 3. Git-Server: install gitleaks v8.30.1 + git + openssh-server, configure bare repo + pre-receive hook
    print(f"[INFO] Installing Gitleaks v{GITLEAKS_VER} & GitOps SSH server on Git-Server ...", flush=True)
    dexec(git_srv, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl tar ca-certificates git openssh-server
        mkdir -p /etc/gitleaks /srv/git /tmp/gl-inst
        if [ ! -x /usr/local/bin/gitleaks ]; then
            cd /tmp/gl-inst
            curl -fsSL -o gl.tgz "https://github.com/gitleaks/gitleaks/releases/download/v{GITLEAKS_VER}/gitleaks_{GITLEAKS_VER}_linux_x64.tar.gz"
            tar -xzf gl.tgz
            install -m 755 gitleaks /usr/local/bin/gitleaks
            rm -rf /tmp/gl-inst
        fi
        ssh-keygen -A >/dev/null 2>&1 || true
        id git >/dev/null 2>&1 || adduser -D -s /bin/sh git
        passwd -u git >/dev/null 2>&1 || echo 'git:LabGitOnly123!' | chpasswd
        mkdir -p /home/git/.ssh
        chmod 700 /home/git/.ssh
        rm -rf /srv/git/netops-fabric.git
        git init --bare /srv/git/netops-fabric.git >/dev/null
        chown -R git:git /srv/git/netops-fabric.git /home/git/.ssh
        sed -i 's/^#*PubkeyAuthentication.*/PubkeyAuthentication yes/' /etc/ssh/sshd_config
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 172.16.230.10/24 dev eth0
        ip route replace default via 172.16.230.1
    """)
    dexec(git_srv, "cat > /home/git/.ssh/authorized_keys && chmod 600 /home/git/.ssh/authorized_keys && chown git:git /home/git/.ssh/authorized_keys", input_bytes=pub_key)
    dexec(git_srv, "cat > /etc/gitleaks/gitleaks.toml", input_bytes=(CONFIGS / "gitleaks.toml").read_bytes())
    dexec(git_srv, "cat > /srv/git/netops-fabric.git/hooks/pre-receive && chmod +x /srv/git/netops-fabric.git/hooks/pre-receive && chown git:git /srv/git/netops-fabric.git/hooks/pre-receive", input_bytes=(CONFIGS / "pre-receive").read_bytes())
    dexec(git_srv, "killall sshd 2>/dev/null || true", check=False)
    dexec(git_srv, "/usr/sbin/sshd")

    gver = dexec(git_srv, "/usr/local/bin/gitleaks version").strip()
    print(f"[OK] Gitleaks {gver} & GitOps pre-receive gate ready! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
