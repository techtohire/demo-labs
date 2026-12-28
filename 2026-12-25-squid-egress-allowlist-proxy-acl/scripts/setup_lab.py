#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Squid v5.5 Zero-Trust Egress Allowlist Proxy Lab and enforces air-gapped OOB teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-squid-egress-allowlist-proxy-acl")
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
        r = subprocess.run(["docker", "exec", cid, "true"], capture_output=True)
        if r.returncode == 0:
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
    for name in ("Corp-Client", "Edge-FRR-FW", "DMZ-Squid-Proxy", "WAN-Sim-Targets"):
        wait_container(cids[name])

    client, fw, proxy, wan = cids["Corp-Client"], cids["Edge-FRR-FW"], cids["DMZ-Squid-Proxy"], cids["WAN-Sim-Targets"]

    print("[setup] Provisioning Corp-Client via temporary OOB eth1...")
    provision_pkgs(client, "eth1", "curl", "curl")

    print("[setup] Provisioning Edge-FRR-FW via temporary OOB eth3...")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print("[setup] Provisioning DMZ-Squid-Proxy (Squid v5.5) via temporary OOB eth1...")
    provision_pkgs(proxy, "eth1", "squid", "squid curl")

    print("[setup] Provisioning WAN-Sim-Targets via temporary OOB eth1...")
    provision_pkgs(wan, "eth1", "curl", "python3 curl")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((client, "eth1"), (fw, "eth3"), (proxy, "eth1"), (wan, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Configure lab addressing & routing
    # Corp-Client: 10.45.10.10/24 via 10.45.10.1
    dexec(
        client,
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.45.10.10/24 dev eth0 && "
        "ip route replace default via 10.45.10.1",
    )

    # Edge-FRR-FW: LAN eth0 10.45.10.1/24 | DMZ eth1 172.16.45.1/24 | WAN eth2 198.51.100.1/24
    # Enforce STRICT Zero-Trust Egress Firewall:
    # - ALLOW LAN (10.45.10.0/24) -> DMZ-Squid-Proxy (172.16.45.10:3128) ONLY
    # - ALLOW DMZ-Squid-Proxy (172.16.45.10) -> WAN-Sim-Targets (198.51.100.10:80)
    # - EXPLICIT DROP direct LAN (10.45.10.0/24) -> WAN (198.51.100.0/24) bypass!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.45.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.45.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 198.51.100.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.45.10.0/24 -d 172.16.45.10 -p tcp --dport 3128 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth1 -o eth2 -s 172.16.45.10 -d 198.51.100.10 -p tcp --dport 80 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.45.10.0/24 -d 198.51.100.0/24 -j DROP",
    )

    # DMZ-Squid-Proxy: 172.16.45.10/24 via 172.16.45.1 + local /etc/hosts for air-gapped domain resolution!
    dexec(
        proxy,
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.45.10/24 dev eth0 && "
        "ip route replace default via 172.16.45.1 && "
        "cat <<'HOSTS' > /etc/hosts\n"
        "127.0.0.1 localhost squid-egress-gw.corp.lab\n"
        "198.51.100.10 updates.corp.lab api.trusted.lab evil-c2.attacker.lab exfil.shadow.lab\n"
        "HOSTS",
    )

    # WAN-Sim-Targets: 198.51.100.10/24 via 198.51.100.1 + ThreadingHTTPServer
    dexec(
        wan,
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 198.51.100.10/24 dev eth0 && "
        "ip route replace default via 198.51.100.1",
    )
    subprocess.run(["docker", "cp", str(CFG_DIR / "wan_targets.py"), f"{wan}:/usr/local/bin/wan_targets.py"], check=True)
    dexec(wan, "kill $(pidof python3) 2>/dev/null || true; sleep 0.3; nohup python3 /usr/local/bin/wan_targets.py >/var/log/wan.log 2>&1 &")

    # Deploy configs/squid.conf & start Squid v5.5 cleanly
    subprocess.run(["docker", "cp", str(CFG_DIR / "squid.conf"), f"{proxy}:/etc/squid/squid.conf"], check=True)
    dexec(
        proxy,
        "mkdir -p /var/log/squid /run && chown -R squid:squid /var/log/squid && "
        "kill $(pidof squid) 2>/dev/null || true; sleep 0.5; rm -f /run/squid.pid /var/log/squid/access.log && "
        "squid -k parse -f /etc/squid/squid.conf && "
        "nohup squid -N -f /etc/squid/squid.conf >/var/log/squid/stdout.log 2>&1 &",
    )
    time.sleep(2.5)
    print("[setup] Lab provisioning complete — Squid v5.5 Zero-Trust Egress Proxy online!")


if __name__ == "__main__":
    main()
