#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Nornir 3.7.0, OpenSSH pubkey-only Spine/Leaf FRR routers, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nornir-inventory-bgp-intent-audit")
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
    dexec(cid, f"ip route del default 2>/dev/null || true; ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started":
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Nornir-Controller", "Mgmt-FRR-FW", "Spine-FRR-1", "Leaf-FRR-1", "Corp-User")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages & Nornir 3.7.0 via temporary OOB NAT
    provision_pkgs(cids["Mgmt-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Spine-FRR-1"], "eth1", "command -v sshd", "openssh-server")
    provision_pkgs(cids["Leaf-FRR-1"], "eth1", "command -v sshd", "openssh-server")
    provision_pkgs(cids["Corp-User"], "eth1", "command -v nc", "netcat-openbsd")
    provision_pkgs(cids["Nornir-Controller"], "eth1", "python3 -c 'import nornir, paramiko'", "py3-pip py3-paramiko openssh-client")
    chk_nr = subprocess.run(["docker", "exec", cids["Nornir-Controller"], "sh", "-lc", "python3 -c 'import nornir'"], capture_output=True)
    if chk_nr.returncode != 0:
        dexec(cids["Nornir-Controller"], "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["Nornir-Controller"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(cids["Nornir-Controller"], "pip install --no-cache-dir nornir >/dev/null 2>&1")
    print("[setup] Nornir 3.7.0, Paramiko, OpenSSH on Spine/Leaf, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Mgmt-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    for n in ("Nornir-Controller", "Spine-FRR-1", "Leaf-FRR-1", "Corp-User"):
        dexec(cids[n], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.71.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.71.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.71.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(cids["Nornir-Controller"], "ip addr flush dev eth0; ip addr add 10.71.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.71.10.1")
    dexec(cids["Spine-FRR-1"], "ip addr flush dev eth0; ip addr add 172.16.71.11/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.71.1")
    dexec(cids["Leaf-FRR-1"], "ip addr flush dev eth0; ip addr add 172.16.71.12/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.71.1")
    dexec(cids["Corp-User"], "ip addr flush dev eth0; ip addr add 10.71.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.71.30.1")

    # 4. Deploy Mgmt-FRR-FW policy
    dcp(DEMO_DIR / "configs" / "mgmt-firewall.sh", cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # 5. Generate Ed25519 automation key on Nornir-Controller & configure hardened OpenSSH + FRR intent baseline on Spine & Leaf
    dexec(cids["Nornir-Controller"], "mkdir -p /root/.ssh && chmod 700 /root/.ssh && rm -f /root/.ssh/id_ed25519* /root/.ssh/known_hosts && ssh-keygen -t ed25519 -N '' -f /root/.ssh/id_ed25519 >/dev/null")
    pub_key = dexec(cids["Nornir-Controller"], "cat /root/.ssh/id_ed25519.pub")

    for name, ip, lo, asn in (
        ("Spine-FRR-1", "172.16.71.11", "10.255.71.1/32", 65101),
        ("Leaf-FRR-1", "172.16.71.12", "10.255.71.2/32", 65201),
    ):
        cid = cids[name]
        rid = lo.split("/")[0]
        dexec(
            cid,
            "pgrep -x bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1; sleep 1; "
            f"vtysh -c 'conf t' -c 'hostname {name}' -c 'interface lo' -c 'ip address {lo}' -c 'exit' "
            f"-c 'router bgp {asn}' -c 'bgp router-id {rid}' -c 'exit' -c 'end' -c 'write memory' >/dev/null",
        )
        dexec(
            cid,
            f"mkdir -p /root/.ssh && chmod 700 /root/.ssh && echo '{pub_key}' > /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys && "
            "ssh-keygen -A >/dev/null 2>&1 && "
            "cat <<'EOF' > /etc/ssh/sshd_config\n"
            "Port 22\n"
            "PermitRootLogin prohibit-password\n"
            "PasswordAuthentication no\n"
            "PubkeyAuthentication yes\n"
            "EOF\n"
            "killall sshd 2>/dev/null || true; /usr/sbin/sshd",
        )
        host_pub = dexec(cid, "cat /etc/ssh/ssh_host_ed25519_key.pub")
        key_parts = " ".join(host_pub.split()[:2])
        dexec(cids["Nornir-Controller"], f"echo '{ip} {key_parts}' >> /root/.ssh/known_hosts")

    # 6. Deploy Nornir inventory YAML & intent engine on Nornir-Controller
    dexec(cids["Nornir-Controller"], "mkdir -p /etc/nornir")
    for fname in ("config.yaml", "hosts.yaml", "groups.yaml", "defaults.yaml"):
        dcp(DEMO_DIR / "configs" / fname, cids["Nornir-Controller"], f"/etc/nornir/{fname}")
    dcp(DEMO_DIR / "configs" / "nornir_intent.py", cids["Nornir-Controller"], "/usr/local/bin/nornir_intent.py")

    ver = dexec(cids["Nornir-Controller"], "python3 -c 'import nornir; print(nornir.__version__)'")
    print(f"[setup] Nornir v{ver} + Spine-FRR-1 (AS65101) & Leaf-FRR-1 (AS65201) live & air-gapped!")


if __name__ == "__main__":
    main()
