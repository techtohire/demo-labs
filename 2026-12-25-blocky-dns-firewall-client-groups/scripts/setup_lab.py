#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Blocky v0.39.0 DNS Firewall, Upstream dnsmasq, and 4-Zone Edge-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-blocky-dns-firewall-client-groups")
BLOCKY_VERSION = os.environ.get("BLOCKY_VERSION", "v0.39.0")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    out = (res.stdout + res.stderr).strip()
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{out}")
    return res.returncode, out


def wait_container(pid: str, name: str) -> str:
    for _ in range(30):
        nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
        cid = nodes[name].get("properties", {}).get("container_id")
        if cid:
            return cid
        time.sleep(0.5)
    raise RuntimeError(f"Container ID missing for {name}")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    if projs[0].get("status") != "opened":
        api("POST", f"/v2/projects/{pid}/open")

    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started" and n.get("node_type") in ("docker", "nat", "ethernet_switch"):
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(2.0)

    names = ("Corp-Client", "Edge-FRR-FW", "Blocky-DNS-FW", "Upstream-DNS", "Guest-Untrusted")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Corp-Client": "eth1", "Edge-FRR-FW": "eth4", "Blocky-DNS-FW": "eth1", "Upstream-DNS": "eth1", "Guest-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    # Install blocky v0.39.0 static Go binary on Blocky-DNS-FW
    url = f"https://github.com/0xERR0R/blocky/releases/download/{BLOCKY_VERSION}/blocky_{BLOCKY_VERSION}_Linux_x86_64.tar.gz"
    dexec(
        cids["Blocky-DNS-FW"],
        f"apk add --no-cache curl bind-tools >/dev/null && wget -qO- {url} | tar -xz -C /usr/local/bin blocky && chmod +x /usr/local/bin/blocky && blocky version | head -n 3",
    )
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null && command -v iptables-nft >/dev/null")
    dexec(cids["Upstream-DNS"], "apk add --no-cache dnsmasq bind-tools >/dev/null")
    dexec(cids["Corp-Client"], "apk add --no-cache bind-tools curl >/dev/null")
    dexec(cids["Guest-Untrusted"], "apk add --no-cache bind-tools curl >/dev/null")
    print(f"[setup] Blocky {BLOCKY_VERSION}, dnsmasq, dig, curl, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab (remove OOB switch & NAT)
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 4 routed zones
    dexec(cids["Corp-Client"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.83.10.10/24 dev eth0; ip route replace default via 10.83.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.83.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.83.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.83.20.1/24 dev eth2; "
        "ip addr flush dev eth3; ip link set eth3 up; ip addr add 10.83.30.1/24 dev eth3",
    )
    dexec(cids["Blocky-DNS-FW"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.83.10/24 dev eth0; ip route replace default via 172.16.83.1")
    dexec(cids["Upstream-DNS"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.83.20.10/24 dev eth0; ip route replace default via 10.83.20.1")
    dexec(cids["Guest-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.83.30.10/24 dev eth0; ip route replace default via 10.83.30.1")

    # Apply Edge-FRR-FW forced DNS firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # Start authoritative Upstream-DNS (:53)
    dexec(cids["Upstream-DNS"], "killall dnsmasq 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "upstream-dnsmasq.conf"), f"{cids['Upstream-DNS']}:/etc/dnsmasq.conf"], check=True)
    dexec(cids["Upstream-DNS"], "dnsmasq -C /etc/dnsmasq.conf")

    # Validate & start Blocky v0.39.0 (:53 + :4000)
    dexec(cids["Blocky-DNS-FW"], "mkdir -p /etc/blocky && killall blocky 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "blocky-config.yml"), f"{cids['Blocky-DNS-FW']}:/etc/blocky/config.yml"], check=True)
    dexec(cids["Blocky-DNS-FW"], "blocky validate --config /etc/blocky/config.yml")
    dexec(cids["Blocky-DNS-FW"], "nohup blocky --config /etc/blocky/config.yml >/var/log/blocky.log 2>&1 </dev/null &")
    time.sleep(2.0)
    print("[setup] Blocky v0.39.0 DNS Firewall + Upstream-DNS + 4-Zone Edge-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
