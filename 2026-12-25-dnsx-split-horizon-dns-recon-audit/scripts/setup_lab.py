#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions dnsx v1.3.1, dnsmasq split-horizon views, and Edge-FRR-FW firewall.

Installs packages via temporary OOB NAT, then disables ALL OOB interfaces so verification runs 100% air-gapped.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-dnsx-split-horizon-dns-recon-audit")
DNSX_URL = os.environ.get(
    "DNSX_URL",
    "https://github.com/projectdiscovery/dnsx/releases/download/v1.3.1/dnsx_1.3.1_linux_amd64.zip",
)
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str, payload=None):
    url = f"{GNS3_SERVER}{path}"
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def get_cids(pid: str) -> dict:
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return (res.stdout + res.stderr).strip()


def dcp(local_path: Path, cid: str, remote_path: str):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    print(f"[setup] Starting nodes in {PROJECT_NAME}...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(4)
    cids = get_cids(pid)

    # Step 1: Provision packages + static dnsx binary via temp OOB NAT (idempotent)
    oob_specs = {
        "Audit-Scanner": ("eth1", "curl unzip bind-tools iproute2", "dnsx"),
        "Edge-FRR-FW": ("eth3", "iptables tcpdump iproute2", "tcpdump"),
        "DMZ-DNS": ("eth1", "dnsmasq iproute2", "dnsmasq"),
        "Internal-DNS": ("eth1", "dnsmasq bind-tools iproute2", "dnsmasq"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_specs.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
            if name == "Audit-Scanner":
                dexec(cid, f"""
                    curl -sfL "{DNSX_URL}" -o /tmp/dnsx.zip
                    unzip -qo /tmp/dnsx.zip -d /tmp/dnsx_bin
                    mv /tmp/dnsx_bin/dnsx /usr/local/bin/dnsx
                    chmod 755 /usr/local/bin/dnsx
                    rm -rf /tmp/dnsx.zip /tmp/dnsx_bin
                """)
        else:
            print(f"[setup] {name} already provisioned ({sentinel} found).")

    # Step 2: Shut down all OOB interfaces for strict air-gapped verification
    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for name, (oob_if, _, _) in oob_specs.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    # Step 3: Configure Edge-FRR-FW (3-zone router + perimeter firewall blocking WAN -> Internal DNS!)
    print("[setup] Configuring Edge-FRR-FW (WAN .30.1 | DMZ 172.16.39.1 | Internal .20.1)...")
    dexec(cids["Edge-FRR-FW"], """
        hostname Edge-FRR-FW
        for i in eth0 eth1 eth2; do ip addr flush dev $i; ip link set $i up; done
        ip addr add 10.39.30.1/24 dev eth0
        ip addr add 172.16.39.1/24 dev eth1
        ip addr add 10.39.20.1/24 dev eth2
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        iptables-nft -F
        iptables-nft -P FORWARD DROP
        iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        # Permit WAN Audit-Scanner -> DMZ-DNS (UDP/TCP 53 ONLY)
        iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.39.10 -p udp --dport 53 -j ACCEPT
        iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.39.10 -p tcp --dport 53 -j ACCEPT
        # Explicit DROP & count WAN -> Internal DNS bypass attempts
        iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.39.20.10 -p udp --dport 53 -j DROP
        iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.39.20.10 -p tcp --dport 53 -j DROP
    """)

    # Step 4: Configure Audit-Scanner (WAN 10.39.30.10/24)
    print("[setup] Configuring Audit-Scanner (10.39.30.10/24)...")
    dcp(CFG_DIR / "wordlist.txt", cids["Audit-Scanner"], "/etc/wordlist.txt")
    dexec(cids["Audit-Scanner"], """
        hostname Audit-Scanner
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.39.30.10/24 dev eth0
        ip route replace default via 10.39.30.1 dev eth0
    """)

    # Step 5: Configure DMZ-DNS (172.16.39.10/24 — Phase 1 Leaky view active initially)
    print("[setup] Configuring DMZ-DNS (172.16.39.10/24 — Phase 1 Leaky Split-Horizon View)...")
    dcp(CFG_DIR / "dnsmasq-leaky.conf", cids["DMZ-DNS"], "/etc/dnsmasq-leaky.conf")
    dcp(CFG_DIR / "dnsmasq-hardened.conf", cids["DMZ-DNS"], "/etc/dnsmasq-hardened.conf")
    dexec(cids["DMZ-DNS"], """
        hostname DMZ-DNS
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.39.10/24 dev eth0
        ip route replace default via 172.16.39.1 dev eth0
        kill $(pidof dnsmasq) 2>/dev/null || true
        rm -f /var/log/dnsmasq-dmz.log
        dnsmasq -C /etc/dnsmasq-leaky.conf
    """)

    # Step 6: Configure Internal-DNS (10.39.20.10/24 — Private Internal View)
    print("[setup] Configuring Internal-DNS (10.39.20.10/24 — Private Internal Split-Horizon View)...")
    dcp(CFG_DIR / "dnsmasq-internal.conf", cids["Internal-DNS"], "/etc/dnsmasq-internal.conf")
    dexec(cids["Internal-DNS"], """
        hostname Internal-DNS
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.39.20.10/24 dev eth0
        ip route replace default via 10.39.20.1 dev eth0
        kill $(pidof dnsmasq) 2>/dev/null || true
        rm -f /var/log/dnsmasq-internal.log
        dnsmasq -C /etc/dnsmasq-internal.conf
    """)

    time.sleep(2)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
