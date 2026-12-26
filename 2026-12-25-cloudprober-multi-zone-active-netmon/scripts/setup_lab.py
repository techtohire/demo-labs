#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions cloudprober v0.14.7, Dual App Services & 3-Zone Edge-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-cloudprober-multi-zone-active-netmon")
CP_VERSION = os.environ.get("CLOUDPROBER_VERSION", "v0.14.7")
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

    names = ("Cloudprober-Monitor", "Edge-FRR-FW", "App-Service-A", "App-Service-B", "WAN-Scanner")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Cloudprober-Monitor": "eth1", "Edge-FRR-FW": "eth3", "App-Service-A": "eth1", "App-Service-B": "eth1", "WAN-Scanner": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    url = f"https://github.com/cloudprober/cloudprober/releases/download/{CP_VERSION}/cloudprober-{CP_VERSION}-linux-x86_64.tar.gz"
    dexec(
        cids["Cloudprober-Monitor"],
        f"apk add --no-cache curl >/dev/null && wget -qO- {url} | tar -xz -C /tmp && find /tmp -name cloudprober -type f -exec mv {{}} /usr/local/bin/cloudprober \\; && chmod +x /usr/local/bin/cloudprober && cloudprober --version",
    )
    dexec(cids["App-Service-A"], "apk add --no-cache python3 >/dev/null")
    dexec(cids["App-Service-B"], "apk add --no-cache python3 >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["WAN-Scanner"], "apk add --no-cache netcat-openbsd curl >/dev/null")
    print(f"[setup] Cloudprober {CP_VERSION}, Python3, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed zones
    dexec(cids["Cloudprober-Monitor"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.89.10.10/24 dev eth0; ip route replace default via 10.89.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.89.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.89.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.89.30.1/24 dev eth2",
    )
    dexec(cids["App-Service-A"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.89.10/24 dev eth0; ip route replace default via 172.16.89.1")
    dexec(cids["App-Service-B"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.89.20/24 dev eth0; ip route replace default via 172.16.89.1")
    dexec(cids["WAN-Scanner"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.89.30.10/24 dev eth0; ip route replace default via 10.89.30.1")

    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    for svc_node, svc_label in [("App-Service-A", "app-service-a"), ("App-Service-B", "app-service-b")]:
        dexec(cids[svc_node], "killall python3 2>/dev/null || true", check=False)
        subprocess.run(["docker", "cp", str(CFG_DIR / "app_health_server.py"), f"{cids[svc_node]}:/usr/local/bin/app_health_server.py"], check=True)
        dexec(cids[svc_node], f"chmod +x /usr/local/bin/app_health_server.py && SVC_NAME={svc_label} nohup python3 /usr/local/bin/app_health_server.py >/var/log/app.log 2>&1 </dev/null &")

    dexec(cids["Cloudprober-Monitor"], "mkdir -p /etc/cloudprober && killall cloudprober 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "cloudprober.cfg"), f"{cids['Cloudprober-Monitor']}:/etc/cloudprober/cloudprober.cfg"], check=True)
    dexec(cids["Cloudprober-Monitor"], "nohup /usr/local/bin/cloudprober --config_file=/etc/cloudprober/cloudprober.cfg >/var/log/cloudprober.log 2>&1 </dev/null &")
    time.sleep(3.5)
    print(f"[setup] Cloudprober {CP_VERSION} (:9313 Prometheus) + Dual App Services + Edge-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
