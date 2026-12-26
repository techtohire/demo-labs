#!/usr/bin/env python3
"""Deploy FRR eBGP routing, iptables zone firewall, apps, and live Suricata IDS/IPS into the GNS3 lab.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-suricata-routed-ids-ips")
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api_get(path: str):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def get_nodes():
    projects = api_get("/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME!r} not found. Run scripts/build_gns3_lab.py first.")
    nodes = api_get(f"/v2/projects/{proj['project_id']}/nodes")
    return proj["project_id"], {n["name"]: n for n in nodes}


def dexec(cid: str, cmd: str, check: bool = True):
    res = subprocess.run(
        ["docker", "exec", cid, "sh", "-c", cmd],
        capture_output=True,
        text=True,
    )
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return res


def dcp(local_path: pathlib.Path, cid: str, remote_path: str):
    data = local_path.read_bytes()
    res = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", f"cat > '{remote_path}'"],
        input=data,
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"write to {remote_path} failed: {res.stderr.decode('utf-8', 'replace')}")


def configure_frr_router(pid: str, node: dict, conf_file: pathlib.Path):
    name = node["name"]
    nid = node["node_id"]
    cid = node["properties"]["container_id"]
    print(f"[+] Configuring FRR router {name}...")
    dexec(cid, "sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons")
    dcp(conf_file, cid, "/etc/frr/frr.conf")
    dexec(cid, "chown frr:frr /etc/frr/frr.conf /etc/frr/daemons && chmod 640 /etc/frr/frr.conf")
    api_post(f"/v2/projects/{pid}/nodes/{nid}/stop", {})
    time.sleep(1)
    api_post(f"/v2/projects/{pid}/nodes/{nid}/start", {})
    time.sleep(4)
    dexec(cid, "sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true")


def configure_host(name: str, cid: str, ip_cidr: str, gw: str, server_script: pathlib.Path = None):
    print(f"[+] Configuring host {name} ({ip_cidr}, gw {gw})...")
    dexec(
        cid,
        f"ip addr flush dev eth0 && ip addr add {ip_cidr} dev eth0 && ip link set eth0 up && "
        f"ip route replace default via {gw}",
    )
    if server_script:
        remote = f"/root/{server_script.name}"
        dcp(server_script, cid, remote)
        dexec(cid, f"pkill -f '{server_script.name}' || true", check=False)
        dexec(cid, f"nohup python3 {remote} >/var/log/lab-app.log 2>&1 &")


def setup_suricata(cid: str):
    print("[+] Bringing up OOB-NAT on IDS-FW:eth3 to install Suricata & nftables...")
    dexec(cid, "ip link set eth3 up && udhcpc -i eth3 -q -n -t 8", check=True)
    has_tools = dexec(cid, "which suricata && which nft", check=False).returncode == 0
    if not has_tools:
        print("[+] Installing Suricata and nftables inside IDS-FW via apk...")
        dexec(cid, "apk update && apk add --no-cache suricata nftables")
    else:
        print("[=] Suricata and nftables already installed inside IDS-FW.")

    ver = dexec(cid, "suricata -V").stdout.strip()
    print(f"    {ver}")

    # Remove OOB-NAT default route so WAN/DMZ/Corp data-plane strictly follows eBGP
    dexec(cid, "ip route del default dev eth3 2>/dev/null || true", check=False)

    dexec(cid, "mkdir -p /etc/suricata/rules /var/log/suricata && rm -f /var/log/suricata/eve.json /var/log/suricata/fast.log /var/run/suricata.pid")
    dcp(CONFIGS / "suricata-lab.yaml", cid, "/etc/suricata/suricata-lab.yaml")
    dcp(CONFIGS / "suricata-local.rules", cid, "/etc/suricata/rules/local.rules")
    dcp(CONFIGS / "IDS-FW-nftables.sh", cid, "/root/IDS-FW-nftables.sh")
    dexec(cid, "chmod +x /root/IDS-FW-nftables.sh")

    print("[+] Applying stateful nftables zone firewall policy on IDS-FW...")
    dexec(cid, "/root/IDS-FW-nftables.sh ids")

    print("[+] Testing Suricata configuration and custom rules...")
    dexec(cid, "suricata -T -c /etc/suricata/suricata-lab.yaml")

    print("[+] Starting Suricata IDS daemon on IDS-FW (eth0 + eth2)...")
    dexec(cid, "pkill -x suricata || true", check=False)
    time.sleep(1)
    dexec(cid, "suricata -c /etc/suricata/suricata-lab.yaml --af-packet --pidfile /var/run/suricata.pid -D")
    time.sleep(3)
    ps_out = dexec(cid, "ps aux | grep '[s]uricata'").stdout.strip()
    print(f"    Running: {ps_out}")


def main():
    pid, nodes = get_nodes()
    print(f"[+] Deploying configs to project {PROJECT_NAME} ({pid})")

    configure_frr_router(pid, nodes["Edge-R1"], CONFIGS / "Edge-R1-frr.conf")
    configure_frr_router(pid, nodes["IDS-FW"],  CONFIGS / "IDS-FW-frr.conf")
    configure_frr_router(pid, nodes["Core-R2"], CONFIGS / "Core-R2-frr.conf")

    configure_host("WAN-Client", nodes["WAN-Client"]["properties"]["container_id"], "198.51.100.10/24", "198.51.100.1")
    configure_host("DMZ-Web",    nodes["DMZ-Web"]["properties"]["container_id"],    "172.16.10.10/24",  "172.16.10.1", CONFIGS / "dmz-web-server.py")
    configure_host("Corp-App",   nodes["Corp-App"]["properties"]["container_id"],   "10.10.20.10/24",   "10.10.20.1",  CONFIGS / "corp-app-server.py")

    setup_suricata(nodes["IDS-FW"]["properties"]["container_id"])

    print("[+] Waiting 6s for eBGP convergence...")
    time.sleep(6)
    print("\n=== IDS-FW BGP SUMMARY ===")
    print(dexec(nodes["IDS-FW"]["properties"]["container_id"], "vtysh -c 'show ip bgp summary'").stdout)
    print("[OK] Deployment complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
