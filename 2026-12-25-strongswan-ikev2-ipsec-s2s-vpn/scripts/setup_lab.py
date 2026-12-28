#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions strongSwan IKEv2/IPsec Site-to-Site VPN & enforces air-gapped OOB teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-strongswan-ikev2-ipsec-s2s-vpn")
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
    for name in ("SiteA-Host", "SiteA-VPN-GW", "ISP-WAN-Router", "SiteB-VPN-GW", "SiteB-Host"):
        wait_container(cids[name])

    ha, gwa, isp, gwb, hb = cids["SiteA-Host"], cids["SiteA-VPN-GW"], cids["ISP-WAN-Router"], cids["SiteB-VPN-GW"], cids["SiteB-Host"]

    print("[setup] Provisioning SiteA-Host (curl) via temporary OOB eth1...")
    provision_pkgs(ha, "eth1", "curl", "curl")

    print("[setup] Provisioning SiteA-VPN-GW (strongswan) via temporary OOB eth2...")
    provision_pkgs(gwa, "eth2", "swanctl", "strongswan")

    print("[setup] Provisioning ISP-WAN-Router (tcpdump) via temporary OOB eth2...")
    provision_pkgs(isp, "eth2", "tcpdump", "tcpdump")

    print("[setup] Provisioning SiteB-VPN-GW (strongswan) via temporary OOB eth2...")
    provision_pkgs(gwb, "eth2", "swanctl", "strongswan")

    print("[setup] Provisioning SiteB-Host (python3) via temporary OOB eth1...")
    provision_pkgs(hb, "eth1", "python3", "python3")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((ha, "eth1"), (gwa, "eth2"), (isp, "eth2"), (gwb, "eth2"), (hb, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Configure addressing & routing (ISP has ZERO routes to 10.49.10.0/24 or 10.49.20.0/24!)
    dexec(ha, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.49.10.10/24 dev eth0 && ip route replace default via 10.49.10.1")
    dexec(
        gwa,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.49.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 198.51.100.2/30 dev eth1 && "
        "ip route replace default via 198.51.100.1",
    )
    dexec(
        isp,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 198.51.100.1/30 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 203.0.113.1/30 dev eth1",
    )
    dexec(
        gwb,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.49.20.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 203.0.113.2/30 dev eth1 && "
        "ip route replace default via 203.0.113.1",
    )
    dexec(hb, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.49.20.10/24 dev eth0 && ip route replace default via 10.49.20.1")

    # Start SiteB-Host confidential internal HTTP app serving TOP_SECRET_CORP_PAYLOAD_49
    dexec(
        hb,
        "kill $(pidof python3) 2>/dev/null || true; sleep 0.3; "
        "nohup python3 -c \"from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
        "class H(BaseHTTPRequestHandler):\n"
        "  protocol_version='HTTP/1.1'\n"
        "  def do_GET(self):\n"
        "    b=b'{\\\"site\\\":\\\"SiteB-HQ\\\",\\\"secret\\\":\\\"TOP_SECRET_CORP_PAYLOAD_49\\\"}'\n"
        "    self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)\n"
        "  def log_message(self,*a): return\n"
        "ThreadingHTTPServer(('0.0.0.0',8080),H).serve_forever()\" >/var/log/siteb-app.log 2>&1 &",
    )

    # Deploy swanctl configs & launch strongSwan charon on SiteA-VPN-GW and SiteB-VPN-GW!
    for cid, cfg in ((gwa, "sitea-swanctl.conf"), (gwb, "siteb-swanctl.conf")):
        dexec(cid, "mkdir -p /etc/swanctl/conf.d /run && kill $(pidof charon) 2>/dev/null || true; sleep 0.5; ip xfrm state flush; ip xfrm policy flush")
        subprocess.run(["docker", "cp", str(CFG_DIR / cfg), f"{cid}:/etc/swanctl/conf.d/s2s.conf"], check=True)
        dexec(cid, "nohup /usr/lib/strongswan/charon >/var/log/charon.log 2>&1 &")

    time.sleep(2.5)
    dexec(gwa, "swanctl --load-all")
    dexec(gwb, "swanctl --load-all")
    print("[setup] Loaded strongSwan IKEv2 configs on SiteA & SiteB VPN Gateways!")


if __name__ == "__main__":
    main()
