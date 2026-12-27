#!/usr/bin/env python3
"""Provision Edge-FRR-FW hairpin firewall, Skill-Registry-Origin (:8080), and NVIDIA SkillSpector v2.14.0 Gate (:9000)."""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-skillspector-ai-skill-supplychain-firewall-gate")
PORTABLE_DIR = os.environ.get("SKILLSPECTOR_PORTABLE_DIR", "/tmp/ag_probe/skillspector/portable")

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
    if not os.path.exists(os.path.join(PORTABLE_DIR, "py312", "bin", "python3")):
        sys.exit(f"ERROR: Portable SkillSpector runtime not found at {PORTABLE_DIR}. Set SKILLSPECTOR_PORTABLE_DIR.")

    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # Configure IPs & default routes on endpoints and firewall
    ip_cmds = {
        "AI-Agent-Workstation": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.149.10.10/24 dev eth0; ip route replace default via 10.149.10.1",
        "SkillSpector-Gate": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.149.30.10/24 dev eth0; ip route replace default via 10.149.30.1",
        "Skill-Registry-Origin": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.149.20.10/24 dev eth0; ip route replace default via 10.149.20.1",
        "WAN-Attacker": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 198.51.100.20/24 dev eth0; ip route replace default via 198.51.100.1",
        "Edge-FRR-FW": (
            "for i in eth0 eth1 eth2 eth3; do ip addr flush dev $i; ip link set $i up; done; "
            "ip addr add 10.149.10.1/24 dev eth0; "
            "ip addr add 10.149.30.1/24 dev eth1; "
            "ip addr add 10.149.20.1/24 dev eth2; "
            "ip addr add 198.51.100.1/24 dev eth3"
        ),
    }
    for name, cmd in ip_cmds.items():
        dexec(nodes[name], cmd)
        print(f"Configured {name}")

    # Apply zero-trust hairpin firewall on Edge-FRR-FW
    dcp(os.path.join(CFG, "edge-frr-fw.sh"), nodes["Edge-FRR-FW"], "/tmp/edge-frr-fw.sh")
    print(dexec(nodes["Edge-FRR-FW"], "chmod +x /tmp/edge-frr-fw.sh && /tmp/edge-frr-fw.sh"))

    # Start Skill-Registry-Origin (:8080)
    reg = nodes["Skill-Registry-Origin"]
    dexec(reg, "killall python3 2>/dev/null || true", check=False)
    dcp(os.path.join(CFG, "skill-registry-origin.py"), reg, "/usr/local/bin/skill-registry-origin.py")
    subprocess.run(
        ["docker", "exec", "-d", reg, "sh", "-c", "python3 /usr/local/bin/skill-registry-origin.py >/var/log/registry.log 2>&1"],
        check=True,
    )
    print("Started Skill-Registry-Origin on 10.149.20.10:8080")

    # Stage portable NVIDIA SkillSpector v2.14.0 on SkillSpector-Gate (BIRD Ubuntu 24.04)
    gate = nodes["SkillSpector-Gate"]
    dexec(gate, "pkill -f skillspector-gate.py 2>/dev/null || true; rm -f /var/log/skillspector-alerts.jsonl", check=False)
    has_ss = dexec(gate, "test -x /opt/ss/py312/bin/python3 && echo YES || echo NO")
    if has_ss != "YES":
        dexec(gate, "mkdir -p /opt/ss")
        print("Copying portable Python 3.12 + NVIDIA SkillSpector v2.14.0 into SkillSpector-Gate...")
        dcp(PORTABLE_DIR + "/.", gate, "/opt/ss/")
    dcp(os.path.join(CFG, "skillspector-gate.py"), gate, "/usr/local/bin/skillspector-gate.py")
    ver = dexec(
        gate,
        "PYTHONPATH=/opt/ss/site /opt/ss/py312/bin/python3 -c \"import sys; sys.argv=['skillspector','--version']; from skillspector.cli import app; app()\"",
    )
    print(f"Verified inside SkillSpector-Gate: {ver}")

    subprocess.run(
        [
            "docker", "exec", "-d", gate, "sh", "-c",
            "PYTHONPATH=/opt/ss/site /opt/ss/py312/bin/python3 /usr/local/bin/skillspector-gate.py >/var/log/skillspector-gate.log 2>&1",
        ],
        check=True,
    )
    time.sleep(2.5)
    health = dexec(
        nodes["AI-Agent-Workstation"],
        "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://10.149.30.10:9000/health', timeout=5).read().decode())\"",
    )
    print(f"SkillSpector-Gate health from AI-Agent-Workstation: {health}")


if __name__ == "__main__":
    main()
