#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Unbound DNS + mTLS unbound-control (:8953) & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-unbound-rpz-sinkhole-control-automation")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stdout}\n{res.stderr}")
    return (res.stdout + res.stderr).strip()


def wait_container(cid: str):
    for _ in range(30):
        if subprocess.run(["docker", "exec", cid, "true"], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Container {cid} did not become ready")


def provision_pkgs(cid: str, oob_if: str, sentinel: str, pkgs: str):
    if subprocess.run(["docker", "exec", cid, "sh", "-c", f"command -v {sentinel} >/dev/null 2>&1"]).returncode == 0:
        return
    dexec(
        cid,
        f"ip route flush default || true; ip link set {oob_if} up && udhcpc -q -n -i {oob_if} && "
        f"apk add --no-cache {pkgs}",
    )


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found — run scripts/build_gns3_lab.py first!")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    print(f"[setup] Starting nodes in {PROJECT_NAME}...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = api("GET", f"/v2/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}
    for name in ("NetAuto-Controller", "Edge-FRR-FW", "DMZ-Unbound", "Corp-Client"):
        wait_container(cids[name])

    ctrl, fw, unb, cli = cids["NetAuto-Controller"], cids["Edge-FRR-FW"], cids["DMZ-Unbound"], cids["Corp-Client"]

    print("[setup] Provisioning Unbound + unbound-control + bind-tools + tcpdump via temp OOB...")
    provision_pkgs(ctrl, "eth1", "unbound-control", "unbound bind-tools")
    provision_pkgs(unb, "eth1", "unbound", "unbound openssl")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")
    provision_pkgs(cli, "eth1", "dig", "bind-tools curl")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((ctrl, "eth1"), (fw, "eth3"), (unb, "eth1"), (cli, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(ctrl, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.59.10.10/24 dev eth0 && ip route replace default via 10.59.10.1")
    dexec(unb, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.59.10/24 dev eth0 && ip route replace default via 172.16.59.1")
    dexec(cli, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.59.30.10/24 dev eth0 && ip route replace default via 10.59.30.1")

    # Edge-FRR-FW: Allow NetAuto -> :8953 & :53; allow Corp-Client -> :53 ONLY; DROP Corp-Client -> :8953!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.59.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.59.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.59.30.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.59.30.0/24 -d 172.16.59.10 -p tcp --dport 8953 -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.59.10.0/24 -d 172.16.59.10 -p tcp --dport 8953 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.59.10.0/24 -d 172.16.59.10 -p udp --dport 53 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.59.30.0/24 -d 172.16.59.10 -p udp --dport 53 -j ACCEPT",
    )

    # Generate Unbound mTLS control certificates & distribute client cert/key + server cert to NetAuto-Controller
    dexec(unb, "mkdir -p /etc/unbound /var/log/unbound && unbound-control-setup -d /etc/unbound >/dev/null 2>&1")
    dexec(ctrl, "mkdir -p /etc/unbound")
    for fname in ("unbound_server.pem", "unbound_control.pem", "unbound_control.key"):
        content = dexec(unb, f"cat /etc/unbound/{fname}")
        subprocess.run(
            ["docker", "exec", "-i", ctrl, "sh", "-c", f"cat > /etc/unbound/{fname} && chmod 600 /etc/unbound/{fname}"],
            input=content + "\n",
            text=True,
            check=True,
        )

    # Write minimal client-side unbound-control config on NetAuto-Controller
    ctrl_conf = (
        "remote-control:\\n"
        "    control-enable: yes\\n"
        "    control-interface: 172.16.59.10\\n"
        "    control-port: 8953\\n"
        "    server-cert-file: \"/etc/unbound/unbound_server.pem\"\\n"
        "    control-key-file: \"/etc/unbound/unbound_control.key\"\\n"
        "    control-cert-file: \"/etc/unbound/unbound_control.pem\"\\n"
    )
    dexec(ctrl, f"printf '{ctrl_conf}' > /etc/unbound/ctrl.conf")

    subprocess.run(["docker", "cp", str(CFG_DIR / "unbound.conf"), f"{unb}:/etc/unbound/unbound.conf"], check=True)
    dexec(
        unb,
        "chown -R unbound:unbound /etc/unbound /var/log/unbound && "
        "kill $(pidof unbound) 2>/dev/null || true; sleep 0.3; "
        "unbound -c /etc/unbound/unbound.conf",
    )
    time.sleep(1.5)
    print("[setup] NLnet Labs Unbound (:53) + mTLS unbound-control (:8953) ready in air-gapped 3-zone lab!")


if __name__ == "__main__":
    main()
