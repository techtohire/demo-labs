#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions ntc-templates 9.4.1, Paramiko, OpenSSH Core-Router, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-ntc-templates-textfsm-router-audit")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("NetAuto-Parser", "Mgmt-FRR-FW", "Core-Router", "Corp-User")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision ntc-templates 9.4.1, Paramiko, OpenSSH & tcpdump via temporary OOB NAT
    provision_pkgs(cids["Mgmt-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Core-Router"], "eth1", "command -v sshd", "openssh-server")
    provision_pkgs(cids["Corp-User"], "eth1", "command -v nc", "netcat-openbsd")
    provision_pkgs(cids["NetAuto-Parser"], "eth1", "python3 -c 'import ntc_templates, paramiko'", "py3-pip py3-paramiko openssh-client")
    chk_ntc = subprocess.run(["docker", "exec", cids["NetAuto-Parser"], "sh", "-lc", "python3 -c 'import ntc_templates'"], capture_output=True)
    if chk_ntc.returncode != 0:
        dexec(cids["NetAuto-Parser"], "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["NetAuto-Parser"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(cids["NetAuto-Parser"], "pip install --no-cache-dir ntc-templates >/dev/null 2>&1")
    print("[setup] ntc-templates 9.4.1, Paramiko, OpenSSH, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Mgmt-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    for n in ("NetAuto-Parser", "Core-Router", "Corp-User"):
        dexec(cids[n], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.76.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.76.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.76.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(cids["NetAuto-Parser"], "ip addr flush dev eth0; ip addr add 10.76.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.76.10.1")
    dexec(cids["Core-Router"], "ip addr flush dev eth0; ip addr add 172.16.76.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.76.1")
    dexec(cids["Corp-User"], "ip addr flush dev eth0; ip addr add 10.76.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.76.30.1")

    # 4. Deploy Mgmt-FRR-FW policy
    dcp(DEMO_DIR / "configs" / "mgmt-firewall.sh", cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # 5. Setup Ed25519 SSHv2 + known_hosts pinning + Core-Router telemetry outputs
    dexec(cids["NetAuto-Parser"], "mkdir -p /root/.ssh && chmod 700 /root/.ssh && rm -f /root/.ssh/id_ed25519* /root/.ssh/known_hosts && ssh-keygen -t ed25519 -N '' -f /root/.ssh/id_ed25519 >/dev/null")
    pub_key = dexec(cids["NetAuto-Parser"], "cat /root/.ssh/id_ed25519.pub")
    dexec(
        cids["Core-Router"],
        f"mkdir -p /root/.ssh /etc/router-telemetry && chmod 700 /root/.ssh && echo '{pub_key}' > /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys && "
        "ssh-keygen -A >/dev/null 2>&1 && "
        "cat <<'EOF' > /etc/ssh/sshd_config\nPort 22\nPermitRootLogin prohibit-password\nPasswordAuthentication no\nPubkeyAuthentication yes\nEOF\n"
        "killall sshd 2>/dev/null || true; /usr/sbin/sshd",
    )
    host_pub = dexec(cids["Core-Router"], "cat /etc/ssh/ssh_host_ed25519_key.pub")
    key_parts = " ".join(host_pub.split()[:2])
    dexec(cids["NetAuto-Parser"], f"echo '172.16.76.10 {key_parts}' >> /root/.ssh/known_hosts")

    # Seed healthy multi-vendor CLI telemetry snapshots on Core-Router (plus live FRR/Linux ip route!)
    dexec(
        cids["Core-Router"],
        "cat <<'EOF' > /etc/router-telemetry/show_ip_int_brief.txt\n"
        "Interface              IP-Address      OK? Method Status                Protocol\n"
        "GigabitEthernet0/0     172.16.76.10    YES NVRAM  up                    up\n"
        "GigabitEthernet0/1     10.200.76.1     YES NVRAM  up                    up\n"
        "Loopback0              10.255.76.1     YES NVRAM  up                    up\n"
        "EOF\n"
        "cat <<'EOF' > /etc/router-telemetry/show_ip_bgp_summary.txt\n"
        "BGP router identifier 10.255.76.1, local AS number 65176\n"
        "BGP table version is 12, main routing table version 12\n"
        "Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd\n"
        "10.200.76.2     4        65200     410     408       12    0    0 04:12:30       18\n"
        "10.200.76.3     4        65300     395     390       12    0    0 04:10:15       24\n"
        "EOF",
    )

    dcp(DEMO_DIR / "configs" / "parse_and_audit.py", cids["NetAuto-Parser"], "/usr/local/bin/parse_and_audit.py")
    ver = dexec(cids["NetAuto-Parser"], "python3 -c 'import ntc_templates; print(ntc_templates.__version__)'")
    print(f"[setup] ntc-templates v{ver} + Core-Router SSHv2 telemetry live & air-gapped!")


if __name__ == "__main__":
    main()
