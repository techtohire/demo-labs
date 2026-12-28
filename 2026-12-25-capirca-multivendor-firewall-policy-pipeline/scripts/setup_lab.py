#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Google Capirca, Paramiko SSHv2, OpenSSH on Edge-FRR-FW, and DMZ Services."""
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-capirca-multivendor-firewall-policy-pipeline")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    out = (res.stdout + res.stderr).strip()
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{out}")
    return res.returncode, out


def wait_container(pid: str, name: str) -> str:
    for _ in range(30):
        nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
        cid = nodes[name].get("properties", {}).get("container_id")
        if cid:
            return cid
        time.sleep(0.5)
    raise RuntimeError(f"Container ID missing for {name}")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    if projs[0].get("status") != "opened":
        api("POST", f"/v2/projects/{pid}/open")

    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started" and n.get("node_type") in ("docker", "nat", "ethernet_switch"):
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(2.0)

    cids = {k: wait_container(pid, k) for k in ("Policy-Compiler", "Edge-FRR-FW", "DMZ-Services", "WAN-Untrusted")}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Policy-Compiler": "eth1", "Edge-FRR-FW": "eth3", "DMZ-Services": "eth1", "WAN-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    dexec(
        cids["Policy-Compiler"],
        "apk add --no-cache python3 py3-pip py3-paramiko openssh-client curl netcat-openbsd >/dev/null && "
        "pip install -q --no-cache-dir capirca && python3 -c 'import capirca; print(\"capirca ready\")'",
    )
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump openssh-server >/dev/null")
    dexec(cids["DMZ-Services"], "apk add --no-cache python3 curl >/dev/null")
    dexec(cids["WAN-Untrusted"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    print("[setup] Google Capirca, Paramiko, OpenSSH, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed subnets
    dexec(cids["Policy-Compiler"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.80.10.10/24 dev eth0; ip route replace default via 10.80.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.80.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.80.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.80.30.1/24 dev eth2",
    )
    dexec(cids["DMZ-Services"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.80.10/24 dev eth0; ip route replace default via 172.16.80.1")
    dexec(cids["WAN-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.80.30.10/24 dev eth0; ip route replace default via 10.80.30.1")

    # Configure hardened pubkey-only OpenSSH on Edge-FRR-FW bound strictly to 10.80.10.1 (eth0) + INPUT guard against WAN :22
    dexec(
        cids["Edge-FRR-FW"],
        "ssh-keygen -A >/dev/null 2>&1 && mkdir -p /root/.ssh && chmod 700 /root/.ssh && "
        "cat <<'EOF' > /etc/ssh/sshd_config\n"
        "ListenAddress 10.80.10.1\n"
        "PermitRootLogin prohibit-password\n"
        "PasswordAuthentication no\n"
        "PubkeyAuthentication yes\n"
        "Subsystem sftp /usr/lib/ssh/sftp-server\n"
        "EOF\n"
        "iptables-nft -F INPUT && iptables-nft -A INPUT -i eth2 -p tcp --dport 22 -j DROP && "
        "killall sshd 2>/dev/null || true",
        check=False,
    )
    dexec(cids["Edge-FRR-FW"], "/usr/sbin/sshd")

    # Generate Ed25519 key on Policy-Compiler, authorize on Edge-FRR-FW, pin host key
    dexec(cids["Policy-Compiler"], "mkdir -p /root/.ssh && chmod 700 /root/.ssh && rm -f /root/.ssh/id_ed25519* && ssh-keygen -t ed25519 -N '' -f /root/.ssh/id_ed25519 >/dev/null")
    _, pubkey = dexec(cids["Policy-Compiler"], "cat /root/.ssh/id_ed25519.pub")
    dexec(cids["Edge-FRR-FW"], f"echo '{pubkey}' > /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys && passwd -u root 2>/dev/null || true", check=False)
    dexec(cids["Policy-Compiler"], "ssh-keyscan -t ed25519 10.80.10.1 2>/dev/null > /root/.ssh/known_hosts")

    # Stage Capirca definitions, policies & compiler script on Policy-Compiler
    dexec(cids["Policy-Compiler"], "mkdir -p /etc/capirca/def /etc/capirca/pol /tmp/capirca-out")
    subprocess.run(["docker", "cp", str(CFG_DIR / "def/NETWORK.net"), f"{cids['Policy-Compiler']}:/etc/capirca/def/NETWORK.net"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "def/SERVICES.svc"), f"{cids['Policy-Compiler']}:/etc/capirca/def/SERVICES.svc"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "pol/edge_dmz_phase1.pol"), f"{cids['Policy-Compiler']}:/etc/capirca/pol/edge_dmz_phase1.pol"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "pol/edge_dmz_phase2.pol"), f"{cids['Policy-Compiler']}:/etc/capirca/pol/edge_dmz_phase2.pol"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "compile_and_deploy.py"), f"{cids['Policy-Compiler']}:/usr/local/bin/compile_and_deploy.py"], check=True)
    dexec(cids["Policy-Compiler"], "chmod +x /usr/local/bin/compile_and_deploy.py")

    # Start DMZ-Services (:443, :8443, :5432)
    dexec(cids["DMZ-Services"], "killall python3 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "dmz_services.py"), f"{cids['DMZ-Services']}:/usr/local/bin/dmz_services.py"], check=True)
    dexec(cids["DMZ-Services"], "chmod +x /usr/local/bin/dmz_services.py && nohup python3 /usr/local/bin/dmz_services.py >/var/log/dmz-services.log 2>&1 </dev/null &")
    time.sleep(1.0)
    print("[setup] Google Capirca Policy Compiler + Edge-FRR-FW SSHv2 + DMZ-Services live & air-gapped!")


if __name__ == "__main__":
    main()
