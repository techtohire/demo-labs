#!/usr/bin/env python3
"""
Installs ffuf v2.3.0 on RedTeam-Fuzzer, installs nftables + tcpdump on Edge-FW, deploys
the initial vulnerable DMZ-WebApp on 172.16.190.10:8080, and shuts down all OOB-NAT links.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ffuf-dmz-web-fuzzing-defense")
FFUF_VER = os.environ.get("FFUF_VERSION", "2.3.0")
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


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    red, fw, dmz = nodes["RedTeam-Fuzzer"], nodes["Edge-FW"], nodes["DMZ-WebApp"]

    # 1. Install nftables + tcpdump on Edge-FW, load FRR routing, shut down OOB eth2
    print("[INFO] Configuring Edge-FW (routing + nftables + tcpdump) ...", flush=True)
    dexec(fw, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth2 up
        udhcpc -i eth2 -n -q -t 8 || true
        apk add --no-cache nftables tcpdump
        ip addr flush dev eth2 || true
        ip link set eth2 down || true
    """)
    dexec(fw, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "edge-frr.conf").read_bytes())
    dexec(fw, "cat > /etc/nftables-fuzz-guard.conf", input_bytes=(CONFIGS / "nftables-fuzz-guard.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{fw['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{fw['node_id']}/start", {})
    time.sleep(3)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    fw = nodes["Edge-FW"]
    dexec(fw, "ip addr flush dev eth2 || true && ip link set eth2 down || true && sysctl -w net.ipv4.ip_forward=1 >/dev/null")
    dexec(fw, "nft delete table inet fuzz_guard 2>/dev/null || true", check=False)

    # 2. Deploy DMZ-WebApp in initial vulnerable mode
    dexec(dmz, "cat > /opt/dmz_webapp.py", input_bytes=(CONFIGS / "dmz_webapp.py").read_bytes())
    dexec(dmz, "ip addr flush dev eth0 || true && ip link set eth0 up && ip addr add 172.16.190.10/24 dev eth0 && ip route replace default via 172.16.190.1 && killall python3 2>/dev/null || true")
    dexec(dmz, "python3 /opt/dmz_webapp.py vulnerable >/dev/null 2>&1", detach=True)

    # 3. Install ffuf v2.3.0 + curl on RedTeam-Fuzzer, stage wordlists, shut down OOB eth1
    print(f"[INFO] Installing ffuf v{FFUF_VER} on RedTeam-Fuzzer ...", flush=True)
    dexec(red, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl tar ca-certificates
        mkdir -p /opt/ffuf-lab /tmp/ffuf-inst
        if [ ! -x /usr/local/bin/ffuf ]; then
            cd /tmp/ffuf-inst
            curl -fsSL -o ffuf.tgz "https://github.com/ffuf/ffuf/releases/download/v{FFUF_VER}/ffuf_{FFUF_VER}_linux_amd64.tar.gz"
            tar -xzf ffuf.tgz
            install -m 755 ffuf /usr/local/bin/ffuf
            rm -rf /tmp/ffuf-inst
        fi
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.10/24 dev eth0
        ip route replace default via 198.51.100.1
    """)
    dexec(red, "cat > /opt/ffuf-lab/wordlist-paths.txt", input_bytes=(CONFIGS / "wordlist-paths.txt").read_bytes())
    dexec(red, "cat > /opt/ffuf-lab/wordlist-keys.txt", input_bytes=(CONFIGS / "wordlist-keys.txt").read_bytes())
    fver = dexec(red, "/usr/local/bin/ffuf -V").strip()
    print(f"[OK] {fver} deployed & OOB-NAT isolated! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
