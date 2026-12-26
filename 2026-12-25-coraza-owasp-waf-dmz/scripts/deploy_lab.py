#!/usr/bin/env python3
"""
Deploys and configures all nodes for Demo #9:
OWASP Coraza Layer 7 WAF & Core Rule Set (CRS v4) Routed DMZ Protection Lab.

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-coraza-owasp-waf-dmz")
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


def get_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", "-i", cid, "sh", "-c", cmd], input=input_bytes, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] cmd failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\nSTDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def main():
    pid, nodes = get_nodes()
    print(f"[INFO] Deploying Demo #9 on {PROJECT_NAME} ({pid})")

    # 1. Configure WAN-Client & App-Backend
    print("[1/4] Configuring WAN-Client & App-Backend ...")
    dexec(nodes["WAN-Client"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 203.0.113.10/24 dev eth0
        ip route replace default via 203.0.113.1
    """)
    dexec(nodes["App-Backend"], "cat > /opt/app_backend.py", input_bytes=(CONFIGS / "app_backend.py").read_bytes())
    dexec(nodes["App-Backend"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 172.16.90.10/24 dev eth0
        ip route replace default via 172.16.90.1
        [ -f /run/app_backend.pid ] && kill $(cat /run/app_backend.pid) 2>/dev/null || true
        nohup python3 /opt/app_backend.py >/var/log/app_backend.log 2>&1 &
        echo $! > /run/app_backend.pid
    """)

    # 2. Configure FRR eBGP on Edge-BGP & WAF-GW + download Caddy with OWASP Coraza WAF & CRS v4
    print("[2/4] Pushing FRR eBGP configs & installing Caddy+Coraza WAF + nftables on WAF-GW ...")
    dexec(nodes["Edge-BGP"], "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "Edge-BGP-frr.conf").read_bytes())
    dexec(nodes["Edge-BGP"], "sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons")

    waf = nodes["WAF-GW"]
    dexec(waf, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "WAF-GW-frr.conf").read_bytes())
    dexec(waf, "sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons")
    dexec(waf, "cat > /etc/caddy/Caddyfile", input_bytes=b"" if False else (CONFIGS / "Caddyfile").read_bytes(), check=False)
    dexec(waf, """
        set -e
        mkdir -p /etc/caddy /var/log
        ip link set eth2 up
        udhcpc -i eth2 -n -q -t 8 || true
        apk add --no-cache nftables curl ca-certificates tcpdump
        if [ ! -x /usr/local/bin/caddy ]; then
            curl -fsSL -o /usr/local/bin/caddy "https://caddyserver.com/api/download?os=linux&arch=amd64&p=github.com/corazawaf/coraza-caddy/v2"
            chmod 755 /usr/local/bin/caddy
        fi
        /usr/local/bin/caddy list-modules | grep http.handlers.waf
    """)
    dexec(waf, "cat > /etc/caddy/Caddyfile", input_bytes=(CONFIGS / "Caddyfile").read_bytes())
    dexec(waf, "cat > /opt/WAF-GW-nftables.sh && chmod +x /opt/WAF-GW-nftables.sh", input_bytes=(CONFIGS / "WAF-GW-nftables.sh").read_bytes())

    # 3. Restart Edge-BGP & WAF-GW via GNS3 API so FRR bgpd loads cleanly
    print("[3/4] Restarting Edge-BGP & WAF-GW via GNS3 API so FRR eBGP loads cleanly ...")
    for nm in ("Edge-BGP", "WAF-GW"):
        api("POST", f"/projects/{pid}/nodes/{nodes[nm]['node_id']}/stop", {})
    time.sleep(2)
    for nm in ("Edge-BGP", "WAF-GW"):
        api("POST", f"/projects/{pid}/nodes/{nodes[nm]['node_id']}/start", {})
    time.sleep(5)
    _, nodes = get_nodes()
    waf = nodes["WAF-GW"]

    # Shut OOB eth2, apply anti-bypass nftables policy & launch Caddy + Coraza WAF
    dexec(waf, """
        set -e
        ip link set eth2 down || true
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        sh /opt/WAF-GW-nftables.sh
        killall caddy 2>/dev/null || true
        sleep 1
        rm -f /var/log/coraza-audit.log
        touch /var/log/coraza-audit.log
        nohup /usr/local/bin/caddy run --config /etc/caddy/Caddyfile >/var/log/caddy.log 2>&1 &
        sleep 3
        nft list table inet waf_perimeter
    """)

    # 4. Wait for eBGP Established between Edge-BGP (AS 65090) & WAF-GW (AS 65091)
    print("[4/4] Waiting for eBGP (AS 65090 <-> AS 65091) Established ...")
    for _ in range(25):
        out = dexec(waf, "vtysh -c 'show ip bgp summary'", check=False)
        if "10.255.90.1" in out and (" 1 " in out or " 2 " in out or "00:" in out):
            print("  [OK] eBGP Established!\n" + out.strip())
            break
        time.sleep(2)
    print("[DONE] OWASP Coraza WAF Routed DMZ lab deployed cleanly!")


if __name__ == "__main__":
    main()
