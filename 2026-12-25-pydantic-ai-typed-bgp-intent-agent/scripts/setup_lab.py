#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions PydanticAI 2.54.0 Agent, FRR bgpd Control API & Mgmt-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-pydantic-ai-typed-bgp-intent-agent")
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

    names = ("AI-Agent-Controller", "Mgmt-FRR-FW", "Core-FRR-Router", "Corp-Untrusted")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"AI-Agent-Controller": "eth1", "Mgmt-FRR-FW": "eth3", "Core-FRR-Router": "eth1", "Corp-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    dexec(
        cids["AI-Agent-Controller"],
        "apk add --no-cache python3 py3-pip curl >/dev/null && pip3 install --no-cache-dir pydantic-ai-slim >/dev/null 2>&1 && python3 -c 'import pydantic_ai; print(\"PYDANTIC_AI\", pydantic_ai.__version__)'",
    )
    dexec(cids["Core-FRR-Router"], "apk add --no-cache python3 curl >/dev/null")
    dexec(cids["Mgmt-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["Corp-Untrusted"], "apk add --no-cache netcat-openbsd curl >/dev/null")
    print("[setup] PydanticAI, FRR bgpd, Python3, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed zones
    dexec(cids["AI-Agent-Controller"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.90.10.10/24 dev eth0; ip route replace default via 10.90.10.1")
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.90.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.90.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.90.30.1/24 dev eth2",
    )
    dexec(cids["Core-FRR-Router"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.90.10/24 dev eth0; ip route replace default via 172.16.90.1")
    dexec(cids["Corp-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.90.30.10/24 dev eth0; ip route replace default via 10.90.30.1")

    # Start FRR bgpd AS 65101 on Core-FRR-Router with baseline loopback 10.255.90.1/32
    dexec(
        cids["Core-FRR-Router"],
        "touch /etc/frr/vtysh.conf && (pgrep -x bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1); "
        "ip link add lo90 type dummy 2>/dev/null || true; ip link set lo90 up; ip addr replace 10.255.90.1/32 dev lo90; "
        "ip link add lo198 type dummy 2>/dev/null || true; ip link set lo198 up; ip addr replace 198.51.100.1/24 dev lo198",
    )
    time.sleep(1.0)
    dexec(
        cids["Core-FRR-Router"],
        'vtysh -c "configure terminal" -c "router bgp 65101" -c "bgp router-id 10.255.90.1" '
        '-c "address-family ipv4 unicast" -c "network 10.255.90.1/32" -c "exit-address-family" -c "end"',
    )

    subprocess.run(["docker", "cp", str(CFG_DIR / "mgmt-firewall.sh"), f"{cids['Mgmt-FRR-FW']}:/etc/mgmt-firewall.sh"], check=True)
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    subprocess.run(["docker", "cp", str(CFG_DIR / "bgp_intent_agent.py"), f"{cids['AI-Agent-Controller']}:/usr/local/bin/bgp_intent_agent.py"], check=True)
    dexec(cids["AI-Agent-Controller"], "chmod +x /usr/local/bin/bgp_intent_agent.py")

    dexec(cids["Core-FRR-Router"], "killall python3 2>/dev/null || true; rm -f /var/log/frr-ai-changes.jsonl", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "frr_bgp_api.py"), f"{cids['Core-FRR-Router']}:/usr/local/bin/frr_bgp_api.py"], check=True)
    dexec(cids["Core-FRR-Router"], "chmod +x /usr/local/bin/frr_bgp_api.py && nohup python3 /usr/local/bin/frr_bgp_api.py >/var/log/frr-bgp-api.log 2>&1 </dev/null &")
    time.sleep(1.5)
    print("[setup] PydanticAI BGP Intent Agent + FRR bgpd AS 65101 API (:8080) + Mgmt-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
