#!/usr/bin/env python3
"""Provision IPs, 567-labs/instructor v1.6.4 + OpenAI SDK, firewall API, LLM mock, and tear down OOB NAT."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-instructor-structured-llm-firewall-change-agent"
ROOT = Path(__file__).resolve().parent.parent

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"} if data else {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else None

def dexec(cid, cmd):
    subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True)

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(3.0)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    cids = {k: v["properties"]["container_id"] for k, v in nodes.items() if "container_id" in v.get("properties", {})}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    for name, oob_if in [("Instructor-NetOps-Agent", "eth1"), ("Edge-FRR-FW", "eth3"), ("LLM-And-App-DMZ", "eth1"), ("WAN-Client", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables python3 curl >/dev/null")
    dexec(cids["LLM-And-App-DMZ"], "apk add --no-cache python3 curl tcpdump >/dev/null")
    dexec(cids["WAN-Client"], "apk add --no-cache curl >/dev/null")
    dexec(cids["Instructor-NetOps-Agent"], (
        "apk add --no-cache python3 py3-pip py3-pydantic py3-requests curl >/dev/null && "
        "pip3 install --no-cache-dir openai==1.58.1 tenacity httpx aiohttp docstring-parser jinja2 rich typer >/dev/null && "
        "pip3 install --no-cache-dir --no-deps instructor==1.6.4 >/dev/null && "
        "python3 -c 'import instructor, openai, pydantic; from importlib.metadata import version; print(\"Instructor\", version(\"instructor\"))'"
    ))

    # Tear down OOB NAT
    for name, oob_if in [("Instructor-NetOps-Agent", "eth1"), ("Edge-FRR-FW", "eth3"), ("LLM-And-App-DMZ", "eth1"), ("WAN-Client", "eth1")]:
        dexec(cids[name], f"ip addr flush dev {oob_if} && ip link set {oob_if} down && ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    dexec(cids["Instructor-NetOps-Agent"], "ip addr flush dev eth0; ip addr add 10.110.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.110.10.1")
    dexec(cids["Edge-FRR-FW"], (
        "ip addr flush dev eth0; ip addr add 10.110.10.1/24 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.110.1/24 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up"
    ))
    dexec(cids["LLM-And-App-DMZ"], "ip addr flush dev eth0; ip addr add 172.16.110.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.110.1")
    dexec(cids["WAN-Client"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-fw-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-fw-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-fw-iptables.sh && /usr/local/bin/edge-fw-iptables.sh")

    dcp(ROOT / "configs/fw_control_api.py", cids["Edge-FRR-FW"], "/usr/local/bin/fw_control_api.py")
    dcp(ROOT / "configs/llm_and_app_server.py", cids["LLM-And-App-DMZ"], "/usr/local/bin/llm_and_app_server.py")
    dcp(ROOT / "configs/instructor_agent.py", cids["Instructor-NetOps-Agent"], "/usr/local/bin/instructor_agent.py")

    subprocess.run(["docker", "exec", "-d", cids["Edge-FRR-FW"], "python3", "/usr/local/bin/fw_control_api.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["LLM-And-App-DMZ"], "python3", "/usr/local/bin/llm_and_app_server.py"], check=True)
    time.sleep(1.5)
    print("[setup] Provisioning complete — 567-labs/instructor Agent + LLM Inference API + Edge-FRR-FW Control API live!")

if __name__ == "__main__":
    main()
