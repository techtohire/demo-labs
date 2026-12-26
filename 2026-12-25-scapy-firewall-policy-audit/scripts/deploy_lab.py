#!/usr/bin/env python3
"""Deploy FRR OSPF, nftables stateful zone firewall + strict uRPF, DMZ/Corp apps, and Scapy 2.8.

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
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-scapy-firewall-policy-audit")
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api_get(path: str):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}", data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def get_nodes():
    projects = api_get("/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found. Run scripts/build_gns3_lab.py first.")
    nodes = api_get(f"/v2/projects/{proj['project_id']}/nodes")
    return proj["project_id"], {n["name"]: n for n in nodes}


def dexec(cid: str, cmd: str, check: bool = True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stderr}")
    return res


def dwrite(cid: str, local_path: pathlib.Path, remote_path: str):
    res = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", f"cat > '{remote_path}'"],
        input=local_path.read_bytes(),
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"dwrite {remote_path} failed: {res.stderr.decode()}")


def configure_frr_ospf(pid: str, node: dict, conf_file: pathlib.Path):
    name = node["name"]
    nid = node["node_id"]
    cid = node["properties"]["container_id"]
    print(f"[+] Configuring FRR OSPF router {name}...")
    dexec(cid, "sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons")
    dwrite(cid, conf_file, "/etc/frr/frr.conf")
    dexec(cid, "chown frr:frr /etc/frr/frr.conf /etc/frr/daemons && chmod 640 /etc/frr/frr.conf")
    api_post(f"/v2/projects/{pid}/nodes/{nid}/stop", {})
    time.sleep(1)
    api_post(f"/v2/projects/{pid}/nodes/{nid}/start", {})
    time.sleep(4)
    dexec(cid, "sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true")


def start_tcp_listeners(cid: str, ports: list[int]):
    py = (
        "import socket, threading, time\n"
        "def serve(p):\n"
        "  s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "  s.bind(('0.0.0.0', p)); s.listen(32)\n"
        "  while True:\n"
        "    c,_=s.accept(); c.close()\n"
        f"for p in {ports!r}:\n"
        "  threading.Thread(target=serve, args=(p,), daemon=True).start()\n"
        "time.sleep(86400)\n"
    )
    dexec(cid, "pkill -f '/root/tcp_listeners.py' || true", check=False)
    subprocess.run(["docker", "exec", "-i", cid, "sh", "-c", "cat > /root/tcp_listeners.py"],
                   input=py.encode(), check=True)
    dexec(cid, "nohup python3 /root/tcp_listeners.py >/var/log/lab-listeners.log 2>&1 &")


def main():
    pid, nodes = get_nodes()
    print(f"[+] Deploying Demo 3 to {PROJECT_NAME} ({pid})")

    configure_frr_ospf(pid, nodes["Perimeter-FW"], CONFIGS / "Perimeter-FW-frr.conf")
    configure_frr_ospf(pid, nodes["Corp-R1"],      CONFIGS / "Corp-R1-frr.conf")

    # Install nftables & apply stateful zone firewall + strict uRPF on Perimeter-FW
    cid_fw = nodes["Perimeter-FW"]["properties"]["container_id"]
    print("[+] Installing nftables and applying stateful zone policy + strict uRPF on Perimeter-FW...")
    has_nft = dexec(cid_fw, "which nft", check=False).returncode == 0
    if not has_nft:
        dexec(cid_fw, "ip link set eth3 up && udhcpc -i eth3 -q -n -t 8 >/dev/null")
        dexec(cid_fw, "apk update >/dev/null && apk add --no-cache nftables >/dev/null")
        dexec(cid_fw, "ip route del default dev eth3 2>/dev/null || true", check=False)
    dwrite(cid_fw, CONFIGS / "Perimeter-FW-nftables.sh", "/root/Perimeter-FW-nftables.sh")
    dexec(cid_fw, "chmod +x /root/Perimeter-FW-nftables.sh && /root/Perimeter-FW-nftables.sh")

    # Configure DMZ-App (listeners 443, 8080 allowed + 8443 filtered by Perimeter-FW)
    cid_dmz = nodes["DMZ-App"]["properties"]["container_id"]
    print("[+] Configuring DMZ-App (172.16.30.10/24; TCP listeners 443, 8080, 8443)...")
    dexec(cid_dmz, "ip addr flush dev eth0 && ip addr add 172.16.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.30.1")
    start_tcp_listeners(cid_dmz, [443, 8080, 8443])

    # Configure Corp-DB (listeners 5432, 8000)
    cid_db = nodes["Corp-DB"]["properties"]["container_id"]
    print("[+] Configuring Corp-DB (10.30.40.10/24; TCP listeners 5432, 8000)...")
    dexec(cid_db, "ip addr flush dev eth0 && ip addr add 10.30.40.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.30.40.1")
    start_tcp_listeners(cid_db, [5432, 8000])

    # Configure Scapy-Auditor & install Scapy 2.8 via OOB-NAT
    cid_aud = nodes["Scapy-Auditor"]["properties"]["container_id"]
    print("[+] Configuring Scapy-Auditor (198.51.100.10/24) and installing Scapy...")
    dexec(cid_aud, "ip addr flush dev eth0 && ip addr add 198.51.100.10/24 dev eth0 && ip link set eth0 up")
    has_scapy = dexec(cid_aud, "python3 -c 'import scapy'", check=False).returncode == 0
    if not has_scapy:
        dexec(cid_aud, "ip link set eth1 up && udhcpc -i eth1 -q -n -t 8 >/dev/null")
        dexec(cid_aud, "apk update >/dev/null && apk add --no-cache py3-pip tcpdump >/dev/null")
        dexec(cid_aud, "pip3 install --no-cache-dir scapy >/dev/null")
    dexec(cid_aud, "ip route del default dev eth1 2>/dev/null || true", check=False)
    dexec(cid_aud, "ip route replace default via 198.51.100.1 dev eth0")
    dexec(cid_aud, "mkdir -p /opt/scapy-audit")
    dwrite(cid_aud, ROOT / "scripts" / "scapy_firewall_audit.py", "/opt/scapy-audit/scapy_firewall_audit.py")
    ver = dexec(cid_aud, "python3 -c 'import scapy; print(scapy.__version__)'").stdout.strip()
    print(f"    [OK] Scapy {ver} installed in Scapy-Auditor")

    print("[+] Waiting 8s for OSPF Area 0 convergence between Perimeter-FW and Corp-R1...")
    time.sleep(8)
    print("\n=== CORP-R1 OSPF NEIGHBORS ===")
    print(dexec(nodes["Corp-R1"]["properties"]["container_id"], "vtysh -c 'show ip ospf neighbor'").stdout)
    print("[OK] Demo 3 deployment complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
