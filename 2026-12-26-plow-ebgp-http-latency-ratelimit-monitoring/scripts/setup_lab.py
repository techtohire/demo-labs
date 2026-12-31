#!/usr/bin/env python3
"""Provision dual FRR eBGP (AS 65421 <-> AS 65422), iptables-nft firewall, API-Origin, and plow v1.4.0."""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-plow-ebgp-http-latency-ratelimit-monitoring")
PLOW_BIN_LOCAL = os.environ.get("PLOW_BIN_LOCAL", "/tmp/ag_probe/r34/plow")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "configs")


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"docker exec {cid} failed ({p.returncode}): {cmd}\n{p.stdout}\n{p.stderr}")
    return (p.stdout + p.stderr).strip()


def dcp(src: str, cid: str, dst: str):
    subprocess.run(["docker", "cp", src, f"{cid}:{dst}"], check=True)


def main():
    if not os.path.exists(PLOW_BIN_LOCAL):
        sys.exit(
            f"ERROR: plow binary not found at {PLOW_BIN_LOCAL}. "
            "Download Linux amd64 release from https://github.com/six-ddc/plow/releases and set PLOW_BIN_LOCAL."
        )

    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("properties", {}).get("container_id")}

    # 1. Configure end-host IPs & routes
    host_cmds = {
        "Plow-Monitor": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.142.10.10/24 dev eth0; ip route replace default via 10.142.10.1",
        "API-Origin": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.142.20.10/24 dev eth0; ip route replace default via 10.142.20.1",
        "WAN-Attacker": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 198.51.100.20/24 dev eth0; ip route replace default via 198.51.100.1",
    }
    for name, cmd in host_cmds.items():
        dexec(nodes[name], cmd)
        print(f"Configured {name}")

    # 2. Bring up FRR daemons & apply eBGP configs on both routers
    for rname, cfg_file, ifaces in [
        ("Edge-FRR-AS65421", "edge-frr-as65421.conf", ["eth0", "eth1", "eth2"]),
        ("Core-FRR-AS65422", "core-frr-as65422.conf", ["eth0", "eth1"]),
    ]:
        if rname not in nodes:
            continue
        rcid = nodes[rname]
        up_cmd = "; ".join(f"ip addr flush dev {i}; ip link set {i} up" for i in ifaces)
        dexec(rcid, f"{up_cmd}; sed -i 's/bgpd=no/bgpd=yes/' /etc/frr/daemons; pgrep bgpd >/dev/null || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1")
        time.sleep(0.5)
        dcp(os.path.join(CFG, cfg_file), rcid, "/tmp/frr.conf")
        dexec(rcid, "vtysh -f /tmp/frr.conf && vtysh -c 'write memory' >/dev/null 2>&1 || true")
        print(f"Applied FRR eBGP config on {rname}")

    # Ensure clean qdisc on Core-FRR-AS65422 eth0 (if FRR) or Edge-FRR-AS65421 eth1
    if "Core-FRR-AS65422" in nodes:
        dexec(nodes["Core-FRR-AS65422"], "tc qdisc del dev eth0 root 2>/dev/null || true")
    dexec(nodes["Edge-FRR-AS65421"], "tc qdisc del dev eth1 root 2>/dev/null || true")

    # 3. Apply Edge-FRR-AS65421 firewall
    dcp(os.path.join(CFG, "edge-frr-fw.sh"), nodes["Edge-FRR-AS65421"], "/tmp/edge-frr-fw.sh")
    print(dexec(nodes["Edge-FRR-AS65421"], "chmod +x /tmp/edge-frr-fw.sh && /tmp/edge-frr-fw.sh"))

    # 4. Stage & start API-Origin (:8080)
    dcp(os.path.join(CFG, "api-origin-server.py"), nodes["API-Origin"], "/usr/local/bin/api-origin-server.py")
    dexec(nodes["API-Origin"], "killall python3 2>/dev/null || true")
    subprocess.run(
        ["docker", "exec", "-d", nodes["API-Origin"], "sh", "-c", "python3 /usr/local/bin/api-origin-server.py >/var/log/api-origin.log 2>&1"],
        check=True,
    )

    # 5. Stage plow v1.4.0 on Plow-Monitor
    dcp(PLOW_BIN_LOCAL, nodes["Plow-Monitor"], "/usr/local/bin/plow")
    pver = dexec(nodes["Plow-Monitor"], "chmod +x /usr/local/bin/plow && /usr/local/bin/plow --version")
    print(f"Staged plow {pver} on Plow-Monitor")

    # 6. Wait for eBGP convergence
    for _ in range(25):
        out = dexec(nodes["Edge-FRR-AS65421"], "vtysh -c 'show ip bgp summary'")
        if "172.16.142.2" in out and "Idle" not in out and "Active" not in out and "Connect" not in out:
            print("eBGP AS 65421 <-> AS 65422 ESTABLISHED!")
            break
        time.sleep(1.0)
    print(dexec(nodes["Edge-FRR-AS65421"], "vtysh -c 'show ip route bgp'"))


if __name__ == "__main__":
    main()
