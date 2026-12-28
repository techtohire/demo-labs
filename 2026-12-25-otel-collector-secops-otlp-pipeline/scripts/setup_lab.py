#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions OpenTelemetry Collector v0.167.0, OTLP Sensor & 3-Zone Edge-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-otel-collector-secops-otlp-pipeline")
OTEL_VERSION = os.environ.get("OTELCOL_VERSION", "0.167.0")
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

    names = ("Prod-App-Sensor", "Edge-FRR-FW", "OTel-Collector-Hub", "WAN-Spoofer")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Prod-App-Sensor": "eth1", "Edge-FRR-FW": "eth3", "OTel-Collector-Hub": "eth1", "WAN-Spoofer": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    url = f"https://github.com/open-telemetry/opentelemetry-collector-releases/releases/download/v{OTEL_VERSION}/otelcol_{OTEL_VERSION}_linux_amd64.tar.gz"
    dexec(cids["OTel-Collector-Hub"], f"apk add --no-cache curl >/dev/null && wget -qO- {url} | tar -xz -C /usr/local/bin otelcol && chmod +x /usr/local/bin/otelcol && otelcol --version")
    dexec(cids["Prod-App-Sensor"], "apk add --no-cache python3 curl >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["WAN-Spoofer"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    print(f"[setup] OTel Collector v{OTEL_VERSION}, Python3, curl, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed zones
    dexec(cids["Prod-App-Sensor"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.86.10.10/24 dev eth0; ip route replace default via 10.86.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.86.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.86.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.86.30.1/24 dev eth2",
    )
    dexec(cids["OTel-Collector-Hub"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.86.10/24 dev eth0; ip route replace default via 172.16.86.1")
    dexec(cids["WAN-Spoofer"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.86.30.10/24 dev eth0; ip route replace default via 10.86.30.1")

    # Apply Edge-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # Deploy emit_otlp.py to Prod-App-Sensor
    subprocess.run(["docker", "cp", str(CFG_DIR / "emit_otlp.py"), f"{cids['Prod-App-Sensor']}:/usr/local/bin/emit_otlp.py"], check=True)
    dexec(cids["Prod-App-Sensor"], "chmod +x /usr/local/bin/emit_otlp.py")

    # Validate & start OpenTelemetry Collector v0.167.0
    dexec(cids["OTel-Collector-Hub"], "mkdir -p /etc/otelcol && killall otelcol 2>/dev/null || true; rm -f /var/log/otel-siem-logs.jsonl", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "otelcol-config.yaml"), f"{cids['OTel-Collector-Hub']}:/etc/otelcol/config.yaml"], check=True)
    dexec(cids["OTel-Collector-Hub"], "otelcol validate --config /etc/otelcol/config.yaml")
    dexec(cids["OTel-Collector-Hub"], "nohup otelcol --config /etc/otelcol/config.yaml >/var/log/otelcol.log 2>&1 </dev/null &")
    time.sleep(2.0)
    print(f"[setup] OpenTelemetry Collector v{OTEL_VERSION} (:4318 OTLP/HTTP + :8889 Prometheus + JSONL SIEM) live & air-gapped!")


if __name__ == "__main__":
    main()
