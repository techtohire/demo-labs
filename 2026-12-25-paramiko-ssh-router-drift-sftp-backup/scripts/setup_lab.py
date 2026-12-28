#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Paramiko 2.11.0, FRR + hardened OpenSSH, Ed25519 keys, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-paramiko-ssh-router-drift-sftp-backup")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid[:12]} failed ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}")
    return (res.stdout + res.stderr).strip()


def dcp(src: Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def provision_pkgs(cid: str, oob_iface: str, sentinel: str, pkgs: str):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", sentinel], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("NetAuto-Controller", "Mgmt-FRR-FW", "Core-FRR-R1", "Corp-User")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Install packages via temporary OOB NAT
    provision_pkgs(cids["Mgmt-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["NetAuto-Controller"], "eth1", "python3 -c 'import paramiko'", "py3-paramiko openssh-keygen")
    provision_pkgs(cids["Core-FRR-R1"], "eth1", "test -x /usr/sbin/sshd && test -x /usr/lib/ssh/sftp-server", "openssh-server openssh-sftp-server")
    provision_pkgs(cids["Corp-User"], "eth1", "command -v nc", "netcat-openbsd")
    print("[setup] Paramiko, OpenSSH + SFTP, and tcpdump installed cleanly.")

    # 2. Tear down temporary OOB interfaces so lab runs strictly air-gapped
    dexec(cids["Mgmt-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["NetAuto-Controller"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Core-FRR-R1"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Corp-User"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.63.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.63.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.63.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["NetAuto-Controller"],
        "ip addr flush dev eth0; ip addr add 10.63.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.63.10.1",
    )
    dexec(
        cids["Core-FRR-R1"],
        "ip addr flush dev eth0; ip addr add 172.16.63.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.63.1",
    )
    dexec(
        cids["Corp-User"],
        "ip addr flush dev eth0; ip addr add 10.63.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.63.30.1",
    )

    # 4. Deploy Mgmt-FRR-FW policy
    dcp(DEMO_DIR / "configs" / "mgmt-firewall.sh", cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # 5. Provision Ed25519 keys, pinned known_hosts, hardened sshd, and FRR baseline on Core-FRR-R1
    dexec(cids["NetAuto-Controller"], "mkdir -p /etc/netauto && rm -f /etc/netauto/id_ed25519* && ssh-keygen -q -t ed25519 -N '' -f /etc/netauto/id_ed25519")
    pub_key = dexec(cids["NetAuto-Controller"], "cat /etc/netauto/id_ed25519.pub")

    dexec(cids["Core-FRR-R1"], "mkdir -p /root/.ssh /etc/ssh && chmod 700 /root/.ssh && rm -f /etc/ssh/ssh_host_ed25519_key* && ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key")
    # Unlock root account for pubkey login (Alpine locks root with '!' by default)
    dexec(cids["Core-FRR-R1"], "sed -i 's/^root:!:/root:*:/' /etc/shadow")
    dexec(cids["Core-FRR-R1"], f"printf '%s\\n' '{pub_key}' > /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys")
    dcp(DEMO_DIR / "configs" / "sshd_config", cids["Core-FRR-R1"], "/etc/ssh/sshd_config")
    dexec(cids["Core-FRR-R1"], "pkill -x sshd || true; /usr/sbin/sshd -f /etc/ssh/sshd_config")
    host_pub = dexec(cids["Core-FRR-R1"], "awk '{print $1, $2}' /etc/ssh/ssh_host_ed25519_key.pub")
    dexec(cids["NetAuto-Controller"], f"printf '172.16.63.10 %s\\n' '{host_pub}' > /etc/netauto/known_hosts")

    # Start FRR daemons & set golden loopback
    dexec(cids["Core-FRR-R1"], "/usr/lib/frr/frrinit.sh start >/dev/null 2>&1 || true")
    time.sleep(2)
    dexec(
        cids["Core-FRR-R1"],
        'vtysh -c "configure terminal" -c "hostname Core-FRR-R1" -c "interface lo" -c "ip address 10.255.63.1/32" -c "end" -c "write memory"',
    )

    # Copy Paramiko automation controller script
    dcp(DEMO_DIR / "configs" / "paramiko_remediate.py", cids["NetAuto-Controller"], "/etc/netauto/paramiko_remediate.py")

    ver = dexec(cids["NetAuto-Controller"], "python3 -c 'import paramiko; print(paramiko.__version__)'")
    print(f"[setup] Paramiko v{ver} + hardened Ed25519 OpenSSH + FRR Core-FRR-R1 live & air-gapped!")


if __name__ == "__main__":
    main()
