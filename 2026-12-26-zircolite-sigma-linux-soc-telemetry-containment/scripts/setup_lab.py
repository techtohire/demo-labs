#!/usr/bin/env python3
"""Provision Edge-FRR-FW containment API, DMZ-App-Sensor, and Zircolite v4.12.0 SOC Collector."""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-zircolite-sigma-linux-soc-telemetry-containment")
ZIRCOLITE_DIR = os.environ.get("ZIRCOLITE_DIR", "/tmp/ag_probe/zircolite/dist/Zircolite-4.12.0-linux-x64")
PY312_DIR = os.environ.get("PORTABLE_PY312_DIR", "/tmp/ag_probe/skillspector/portable/py312")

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
    if not os.path.exists(os.path.join(ZIRCOLITE_DIR, "Zircolite")):
        sys.exit(f"ERROR: Zircolite binary not found in {ZIRCOLITE_DIR}. Set ZIRCOLITE_DIR.")
    if not os.path.exists(os.path.join(PY312_DIR, "bin", "python3")):
        sys.exit(f"ERROR: Portable Python 3.12 not found in {PY312_DIR}. Set PORTABLE_PY312_DIR.")

    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}

    for name, cmd in {
        "Branch-Workstation": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.152.10.10/24 dev eth0; ip route replace default via 10.152.10.1",
        "DMZ-App-Sensor": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.152.20.10/24 dev eth0; ip route replace default via 10.152.20.1",
        "Zircolite-SOC-Collector": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.152.30.10/24 dev eth0; ip route replace default via 10.152.30.1",
        "WAN-Attacker": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 198.51.100.20/24 dev eth0; ip route replace default via 198.51.100.1",
        "Edge-FRR-FW": (
            "for i in eth0 eth1 eth2 eth3; do ip addr flush dev $i; ip link set $i up; done; "
            "ip addr add 10.152.10.1/24 dev eth0; ip addr add 10.152.20.1/24 dev eth1; "
            "ip addr add 10.152.30.1/24 dev eth2; ip addr add 198.51.100.1/24 dev eth3"
        ),
    }.items():
        dexec(nodes[name], cmd)
        print(f"Configured {name}")

    # Edge-FRR-FW lockdown + Containment API (:9000)
    fw = nodes["Edge-FRR-FW"]
    dcp(os.path.join(CFG, "edge-frr-fw.sh"), fw, "/tmp/edge-frr-fw.sh")
    print(dexec(fw, "chmod +x /tmp/edge-frr-fw.sh && /tmp/edge-frr-fw.sh"))
    dexec(fw, "killall python3 2>/dev/null || true", check=False)
    dcp(os.path.join(CFG, "edge-containment-api.py"), fw, "/usr/local/bin/edge-containment-api.py")
    subprocess.run(["docker", "exec", "-d", fw, "sh", "-c", "python3 /usr/local/bin/edge-containment-api.py >/var/log/contain-api.log 2>&1"], check=True)
    print("Started Edge-FRR-FW Containment API on 10.152.30.1:9000")

    # DMZ-App-Sensor (:8080)
    app = nodes["DMZ-App-Sensor"]
    dexec(app, "killall python3 2>/dev/null || true", check=False)
    dcp(os.path.join(CFG, "dmz-app-sensor.py"), app, "/usr/local/bin/dmz-app-sensor.py")
    subprocess.run(["docker", "exec", "-d", app, "sh", "-c", "python3 /usr/local/bin/dmz-app-sensor.py >/var/log/dmz-sensor.log 2>&1"], check=True)
    print("Started DMZ-App-Sensor on 10.152.20.10:8080")

    # Stage Zircolite v4.12.0 + portable Python 3.12 on Zircolite-SOC-Collector
    soc = nodes["Zircolite-SOC-Collector"]
    dexec(soc, "pkill -f zircolite-soc-collector.py 2>/dev/null || true; rm -f /var/log/soc-events.jsonl /var/log/zircolite-detections.json", check=False)
    if dexec(soc, "test -x /opt/zirc/Zircolite && echo YES || echo NO") != "YES":
        dexec(soc, "mkdir -p /opt/zirc")
        print("Copying Zircolite v4.12.0 bundle into Zircolite-SOC-Collector...")
        dcp(ZIRCOLITE_DIR + "/.", soc, "/opt/zirc/")
    if dexec(soc, "test -x /opt/py312/bin/python3 && echo YES || echo NO") != "YES":
        dexec(soc, "mkdir -p /opt/py312")
        dcp(PY312_DIR + "/.", soc, "/opt/py312/")
    dcp(os.path.join(CFG, "zircolite-soc-collector.py"), soc, "/usr/local/bin/zircolite-soc-collector.py")
    subprocess.run(
        ["docker", "exec", "-d", soc, "sh", "-c", "/opt/py312/bin/python3 /usr/local/bin/zircolite-soc-collector.py >/var/log/zircolite-soc.log 2>&1"],
        check=True,
    )
    time.sleep(2.0)
    health = dexec(
        nodes["DMZ-App-Sensor"],
        "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://10.152.30.10:9100/health', timeout=5).read().decode())\"",
    )
    print(f"Zircolite-SOC-Collector health from DMZ-App-Sensor: {health}")


if __name__ == "__main__":
    main()
