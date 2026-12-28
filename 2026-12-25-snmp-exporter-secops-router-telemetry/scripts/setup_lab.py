#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Prometheus snmp_exporter v0.31.0, Net-SNMP snmpd, and 4-zone Mgmt-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-snmp-exporter-secops-router-telemetry")
EXPORTER_VER = os.environ.get("SNMP_EXPORTER_VERSION", "0.31.0")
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

    names = ("SecOps-Scraper", "Mgmt-FRR-FW", "SNMP-Exporter-Hub", "Core-FRR-Router", "WAN-Spoofer")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"SecOps-Scraper": "eth1", "Mgmt-FRR-FW": "eth4", "SNMP-Exporter-Hub": "eth1", "Core-FRR-Router": "eth1", "WAN-Spoofer": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    exp_url = f"https://github.com/prometheus/snmp_exporter/releases/download/v{EXPORTER_VER}/snmp_exporter-{EXPORTER_VER}.linux-amd64.tar.gz"
    dexec(
        cids["SNMP-Exporter-Hub"],
        "apk add --no-cache curl tar ca-certificates >/dev/null && "
        f"if [ ! -x /usr/local/bin/snmp_exporter ]; then curl -sSL '{exp_url}' -o /tmp/snmp_exp.tar.gz && tar -xzf /tmp/snmp_exp.tar.gz -C /tmp && mv /tmp/snmp_exporter-{EXPORTER_VER}.linux-amd64/snmp_exporter /usr/local/bin/snmp_exporter && chmod +x /usr/local/bin/snmp_exporter && rm -rf /tmp/snmp_exp*; fi && "
        "/usr/local/bin/snmp_exporter --version 2>&1 | head -n 2",
    )
    dexec(cids["Core-FRR-Router"], "apk add --no-cache net-snmp >/dev/null")
    dexec(cids["Mgmt-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["SecOps-Scraper"], "apk add --no-cache curl net-snmp-tools >/dev/null")
    dexec(cids["WAN-Spoofer"], "apk add --no-cache curl netcat-openbsd net-snmp-tools >/dev/null")
    print(f"[setup] snmp_exporter v{EXPORTER_VER}, net-snmp snmpd, net-snmp-tools, iptables-nft, tcpdump provisioned cleanly.")

    # Air-gap lab: remove OOB nodes & flush OOB interfaces
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 4 routed zones
    dexec(cids["SecOps-Scraper"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.78.10.10/24 dev eth0; ip route replace default via 10.78.10.1")
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.78.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.78.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.78.20.1/24 dev eth2; "
        "ip addr flush dev eth3; ip link set eth3 up; ip addr add 10.78.30.1/24 dev eth3",
    )
    dexec(cids["SNMP-Exporter-Hub"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.78.10/24 dev eth0; ip route replace default via 172.16.78.1")
    dexec(
        cids["Core-FRR-Router"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.78.20.10/24 dev eth0; ip route replace default via 10.78.20.1; "
        "ip link add dummy0 type dummy 2>/dev/null || true; ip link set dummy0 up; ip addr replace 10.255.78.1/32 dev dummy0",
    )
    dexec(cids["WAN-Spoofer"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.78.30.10/24 dev eth0; ip route replace default via 10.78.30.1")

    # Apply Mgmt-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "mgmt-firewall.sh"), f"{cids['Mgmt-FRR-FW']}:/etc/mgmt-firewall.sh"], check=True)
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # Configure & start Net-SNMP snmpd on Core-FRR-Router
    dexec(cids["Core-FRR-Router"], "mkdir -p /etc/snmp && killall snmpd 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "snmpd.conf"), f"{cids['Core-FRR-Router']}:/etc/snmp/snmpd.conf"], check=True)
    dexec(cids["Core-FRR-Router"], "nohup snmpd -f -Lo -C -c /etc/snmp/snmpd.conf >/var/log/snmpd.log 2>&1 </dev/null &")

    # Configure & start Prometheus snmp_exporter on SNMP-Exporter-Hub
    dexec(cids["SNMP-Exporter-Hub"], "mkdir -p /etc/snmp_exporter && killall snmp_exporter 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "snmp.yml"), f"{cids['SNMP-Exporter-Hub']}:/etc/snmp_exporter/snmp.yml"], check=True)
    dexec(
        cids["SNMP-Exporter-Hub"],
        "nohup /usr/local/bin/snmp_exporter --config.file=/etc/snmp_exporter/snmp.yml --web.listen-address=:9116 >/var/log/snmp_exporter.log 2>&1 </dev/null &",
    )

    for _ in range(20):
        rc, out = dexec(cids["SNMP-Exporter-Hub"], "curl -sf http://127.0.0.1:9116/metrics | head -n 5", check=False)
        if rc == 0 and "go_" in out:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("snmp_exporter failed to start on :9116")

    print(f"[setup] Prometheus snmp_exporter v{EXPORTER_VER} + Core-FRR-Router snmpd + 4-zone Mgmt-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
