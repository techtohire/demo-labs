#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Fabric 3.2.3, TWO hardened FRR routers, Ed25519 keys, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-fabric-parallel-frr-fleet-orchestration")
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


def provision_pkgs(cid: str, oob_iface: str, sentinel: str, pkgs: str, post_cmd: str = ""):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", sentinel], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip route del default 2>/dev/null || true; ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
    if post_cmd:
        dexec(cid, post_cmd)


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("NetAuto-Fabric", "Mgmt-FRR-FW", "Core-FRR-R1", "Core-FRR-R2", "Corp-User")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Install Fabric 3.2.3, OpenSSH + SFTP, netcat, and tcpdump via OOB NAT
    provision_pkgs(cids["Mgmt-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(
        cids["NetAuto-Fabric"],
        "eth1",
        "python3 -c 'import fabric'",
        "py3-paramiko py3-pip openssh-keygen",
        "pip3 install --no-cache-dir fabric >/dev/null",
    )
    for rname in ("Core-FRR-R1", "Core-FRR-R2"):
        provision_pkgs(cids[rname], "eth1", "test -x /usr/sbin/sshd && test -x /usr/lib/ssh/sftp-server", "openssh-server openssh-sftp-server")
    provision_pkgs(cids["Corp-User"], "eth1", "command -v nc", "netcat-openbsd")
    print("[setup] Fabric, OpenSSH + SFTP on R1 & R2, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Mgmt-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    for k in ("NetAuto-Fabric", "Core-FRR-R1", "Core-FRR-R2", "Corp-User"):
        dexec(cids[k], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.67.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.67.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.67.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(cids["NetAuto-Fabric"], "ip addr flush dev eth0; ip addr add 10.67.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.67.10.1")
    dexec(cids["Core-FRR-R1"], "ip addr flush dev eth0; ip addr add 172.16.67.11/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.67.1")
    dexec(cids["Core-FRR-R2"], "ip addr flush dev eth0; ip addr add 172.16.67.12/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.67.1")
    dexec(cids["Corp-User"], "ip addr flush dev eth0; ip addr add 10.67.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.67.30.1")

    # 4. Deploy Mgmt-FRR-FW policy
    dcp(DEMO_DIR / "configs" / "mgmt-firewall.sh", cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # 5. Provision Ed25519 keys, hardened sshd & FRR golden loopbacks on BOTH Core-FRR-R1 & Core-FRR-R2
    dexec(cids["NetAuto-Fabric"], "mkdir -p /etc/netauto /root/.ssh && rm -f /etc/netauto/id_ed25519* && ssh-keygen -q -t ed25519 -N '' -f /etc/netauto/id_ed25519")
    pub_key = dexec(cids["NetAuto-Fabric"], "cat /etc/netauto/id_ed25519.pub")

    kh_lines = []
    for rname, ip, lo in (("Core-FRR-R1", "172.16.67.11", "10.255.67.1/32"), ("Core-FRR-R2", "172.16.67.12", "10.255.67.2/32")):
        rcid = cids[rname]
        dexec(rcid, "mkdir -p /root/.ssh /etc/ssh && chmod 700 /root/.ssh && rm -f /etc/ssh/ssh_host_ed25519_key* && ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key")
        dexec(rcid, "sed -i 's/^root:!:/root:*:/' /etc/shadow")
        dexec(rcid, f"printf '%s\\n' '{pub_key}' > /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys")
        dcp(DEMO_DIR / "configs" / "sshd_config", rcid, "/etc/ssh/sshd_config")
        dexec(rcid, "(killall sshd 2>/dev/null || true) && /usr/sbin/sshd -f /etc/ssh/sshd_config")
        hpub = dexec(rcid, "awk '{print $1, $2}' /etc/ssh/ssh_host_ed25519_key.pub")
        kh_lines.append(f"{ip} {hpub}")
        dexec(rcid, "/usr/lib/frr/frrinit.sh start >/dev/null 2>&1 || true")
        time.sleep(1.5)
        dexec(rcid, f'vtysh -c "configure terminal" -c "hostname {rname}" -c "interface lo" -c "ip address {lo}" -c "end" -c "write memory"')

    dexec(cids["NetAuto-Fabric"], "printf '%s\\n' '" + "\\n".join(kh_lines) + "' > /root/.ssh/known_hosts")
    dcp(DEMO_DIR / "configs" / "fabric_fleet.py", cids["NetAuto-Fabric"], "/etc/netauto/fabric_fleet.py")

    ver = dexec(cids["NetAuto-Fabric"], "python3 -c 'import fabric; print(fabric.__version__)'")
    print(f"[setup] Fabric v{ver} + Core-FRR-R1 (.11) & Core-FRR-R2 (.12) live & air-gapped!")


if __name__ == "__main__":
    main()
