#!/usr/bin/env python3
"""Provision Dual-AS FRR eBGP, App-Cluster-DMZ (:8080), Webhook-Alert-Sink (:9090), and Owloops/updo v0.6.3."""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-updo-ebgp-multi-target-uptime-alerting-lab")
UPDO_BIN = os.environ.get("UPDO_BIN", "/tmp/ag_probe/updo/updo")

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
    if not os.path.exists(UPDO_BIN):
        sys.exit(f"ERROR: updo binary not found at {UPDO_BIN}. Set UPDO_BIN.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("properties", {}).get("container_id")}

    for name, cmd in {
        "NOC-Updo-Monitor": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.158.10.10/24 dev eth0; ip route replace default via 10.158.10.1",
        "Edge-FRR-AS65581": (
            "for i in eth0 eth1 eth2 eth3; do ip addr flush dev $i; ip link set $i up; done; "
            "ip addr add 10.158.10.1/24 dev eth0; ip addr add 10.158.12.1/30 dev eth1; "
            "ip addr add 10.158.30.1/24 dev eth2; ip addr add 198.51.100.1/24 dev eth3"
        ),
        "Core-FRR-AS65582": (
            "for i in eth0 eth1; do ip addr flush dev $i; ip link set $i up; done; "
            "ip addr add 10.158.12.2/30 dev eth0; ip addr add 10.158.20.1/24 dev eth1; "
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null"
        ),
        "App-Cluster-DMZ": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.158.20.10/24 dev eth0; ip route replace default via 10.158.20.1",
        "Webhook-Alert-Sink": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.158.30.10/24 dev eth0; ip route replace default via 10.158.30.1",
        "WAN-Attacker": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 198.51.100.20/24 dev eth0; ip route replace default via 198.51.100.1",
    }.items():
        if name not in nodes:
            continue
        dexec(nodes[name], cmd)
        print(f"Configured {name}")

    # Apply Edge-FRR-AS65581 firewall
    dcp(os.path.join(CFG, "edge-frr-fw.sh"), nodes["Edge-FRR-AS65581"], "/tmp/edge-frr-fw.sh")
    print(dexec(nodes["Edge-FRR-AS65581"], "chmod +x /tmp/edge-frr-fw.sh && /tmp/edge-frr-fw.sh"))

    # Start FRR bgpd & load eBGP AS 65581 <-> AS 65582 (skip if Core upgraded to Cisco IOSv)
    for rname, cfg_fn in [("Edge-FRR-AS65581", "edge-frr-bgp.conf"), ("Core-FRR-AS65582", "core-frr-bgp.conf")]:
        if rname not in nodes:
            continue
        cid = nodes[rname]
        dcp(os.path.join(CFG, cfg_fn), cid, "/tmp/bgp-lab.conf")
        dexec(cid, "sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons; pgrep bgpd >/dev/null || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1")
        time.sleep(0.8)
        dexec(cid, "cat /tmp/bgp-lab.conf | vtysh -c 'conf t' $(awk 'NF && $1!=\"!\" {printf \" -c \\\"%s\\\"\", $0}' /tmp/bgp-lab.conf) 2>/dev/null || vtysh -f /tmp/bgp-lab.conf")
        print(f"Started FRR eBGP on {rname}")

    # Wait for eBGP session Established & route 10.158.20.0/24 installed
    for _ in range(25):
        rt = dexec(nodes["Edge-FRR-AS65581"], "ip route show 10.158.20.0/24", check=False)
        if "10.158.12.2" in rt:
            print(f"eBGP converged: Edge-FRR-AS65581 learned {rt}")
            break
        time.sleep(0.5)
    else:
        sys.exit("ERROR: eBGP route 10.158.20.0/24 did not converge.")

    # Start App-Cluster-DMZ (:8080)
    app = nodes["App-Cluster-DMZ"]
    dexec(app, "pkill -9 -f '[a]pp-cluster.py' 2>/dev/null || true", check=False)
    dcp(os.path.join(CFG, "app-cluster.py"), app, "/usr/local/bin/app-cluster.py")
    subprocess.run(["docker", "exec", "-d", app, "sh", "-c", "python3 /usr/local/bin/app-cluster.py >/var/log/app-cluster.log 2>&1"], check=True)

    # Start Webhook-Alert-Sink (:9090)
    sink = nodes["Webhook-Alert-Sink"]
    dexec(sink, "pkill -9 -f '[w]ebhook-sink.py' 2>/dev/null || true", check=False)
    dcp(os.path.join(CFG, "webhook-sink.py"), sink, "/usr/local/bin/webhook-sink.py")
    subprocess.run(["docker", "exec", "-d", sink, "sh", "-c", "python3 /usr/local/bin/webhook-sink.py >/var/log/webhook-sink.log 2>&1"], check=True)

    # Stage updo v0.6.3 + multi-target TOML on NOC-Updo-Monitor
    noc = nodes["NOC-Updo-Monitor"]
    dcp(UPDO_BIN, noc, "/usr/local/bin/updo")
    dexec(noc, "chmod +x /usr/local/bin/updo")
    dcp(os.path.join(CFG, "updo-targets.toml"), noc, "/etc/updo-targets.toml")
    time.sleep(1.0)
    print("Updo version:", dexec(noc, "updo --version"))
    print("Provisioned Owloops/updo v0.6.3 eBGP multi-target uptime & webhook lab!")


if __name__ == "__main__":
    main()
