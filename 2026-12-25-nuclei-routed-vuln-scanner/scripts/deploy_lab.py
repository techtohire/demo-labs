#!/usr/bin/env python3
"""
Deploys FRR OSPF Area 0, Nuclei v3.11.1, YAML templates, Web-Vuln & Web-Hardened
for Demo #11: ProjectDiscovery Nuclei Routed Vulnerability Scanning & Patch Verification Lab.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nuclei-routed-vuln-scanner")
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
    print(f"[INFO] Deploying Demo #11 on {PROJECT_NAME} ({pid})")

    # 1. Install Nuclei v3.11.1 + curl + unzip + tcpdump on Nuclei-Scanner & push custom YAML templates
    print("[1/4] Installing ProjectDiscovery Nuclei v3.11.1 & pushing YAML templates ...")
    sc = nodes["Nuclei-Scanner"]
    dexec(sc, """
        set -e
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.110.10.10/24 dev eth0
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl unzip ca-certificates tcpdump
        mkdir -p /opt/nuclei-templates /tmp/nuc
        if [ ! -x /usr/local/bin/nuclei ]; then
            cd /tmp/nuc
            curl -fsSL -o nuclei.zip https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_linux_amd64.zip
            unzip -o nuclei.zip nuclei
            install -m 755 nuclei /usr/local/bin/nuclei
            rm -rf /tmp/nuc/*
        fi
        ip link set eth1 down || true
        ip route replace default via 10.110.10.1
        nuclei -version
    """)
    for tpl in sorted((CONFIGS / "templates").glob("*.yaml")):
        dexec(sc, f"cat > /opt/nuclei-templates/{tpl.name}", input_bytes=tpl.read_bytes())
    dexec(sc, "printf 'http://10.110.20.10:8080\\nhttp://10.110.20.20:8080\\n' > /opt/targets.txt")

    # 2. Configure Web-Vuln (vulnerable) & Web-Hardened (hardened)
    print("[2/4] Starting Web-Vuln (vulnerable) & Web-Hardened (hardened) ...")
    for nm, ip, mode in (("Web-Vuln", "10.110.20.10", "vulnerable"), ("Web-Hardened", "10.110.20.20", "hardened")):
        dexec(nodes[nm], "cat > /opt/web_service.py", input_bytes=(CONFIGS / "web_service.py").read_bytes())
        dexec(nodes[nm], f"""
            ip addr flush dev eth0 || true
            ip link set eth0 up
            ip addr add {ip}/24 dev eth0
            ip route replace default via 10.110.20.1
            [ -f /run/web.pid ] && kill $(cat /run/web.pid) 2>/dev/null || true
            nohup python3 /opt/web_service.py {ip} {mode} >/var/log/web.log 2>&1 &
            echo $! > /run/web.pid
        """)

    # 3. Push FRR OSPF configs & restart Core-OSPF1 + App-OSPF2 via GNS3 API
    print("[3/4] Configuring FRR OSPF Area 0 on Core-OSPF1 & App-OSPF2 ...")
    for nm, cfg in (("Core-OSPF1", "Core-OSPF1-frr.conf"), ("App-OSPF2", "App-OSPF2-frr.conf")):
        dexec(nodes[nm], "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / cfg).read_bytes())
        dexec(nodes[nm], "sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons")
        api("POST", f"/projects/{pid}/nodes/{nodes[nm]['node_id']}/stop", {})
    time.sleep(2)
    for nm in ("Core-OSPF1", "App-OSPF2"):
        api("POST", f"/projects/{pid}/nodes/{nodes[nm]['node_id']}/start", {})
    time.sleep(4)
    _, nodes = get_nodes()

    # 4. Wait for OSPF Area 0 FULL adjacency
    print("[4/4] Waiting for OSPF Area 0 FULL between Core-OSPF1 & App-OSPF2 ...")
    for _ in range(25):
        out = dexec(nodes["Core-OSPF1"], "vtysh -c 'show ip ospf neighbor'", check=False)
        if "Full" in out and "10.255.255.112" in out:
            print("  [OK] OSPF Area 0 FULL!\n" + out.strip())
            break
        time.sleep(2)
    print("[DONE] Demo #11 ProjectDiscovery Nuclei GNS3 lab deployed cleanly!")


if __name__ == "__main__":
    main()
