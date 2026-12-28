#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions OPA Conftest v0.71.1, Rego v1 policies, Router-Config-Agent, and Mgmt-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-conftest-opa-rego-network-policy-gate")
CONFTEST_VER = os.environ.get("CONFTEST_VERSION", "0.71.1")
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

    cids = {k: wait_container(pid, k) for k in ("Policy-Auditor", "Mgmt-FRR-FW", "Router-Config-Agent", "WAN-Untrusted")}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Policy-Auditor": "eth1", "Mgmt-FRR-FW": "eth3", "Router-Config-Agent": "eth1", "WAN-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    ct_url = f"https://github.com/open-policy-agent/conftest/releases/download/v{CONFTEST_VER}/conftest_{CONFTEST_VER}_Linux_x86_64.tar.gz"
    dexec(
        cids["Policy-Auditor"],
        "apk add --no-cache curl tar ca-certificates python3 >/dev/null && "
        f"if [ ! -x /usr/local/bin/conftest ]; then curl -sSL '{ct_url}' -o /tmp/ct.tar.gz && tar -xzf /tmp/ct.tar.gz -C /usr/local/bin conftest && chmod +x /usr/local/bin/conftest && rm -f /tmp/ct.tar.gz; fi && "
        "/usr/local/bin/conftest --version",
    )
    dexec(cids["Mgmt-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["Router-Config-Agent"], "apk add --no-cache python3 curl >/dev/null")
    dexec(cids["WAN-Untrusted"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    print(f"[setup] OPA Conftest v{CONFTEST_VER}, Python3, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed zones
    dexec(cids["Policy-Auditor"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.81.10.10/24 dev eth0; ip route replace default via 10.81.10.1")
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.81.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.81.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.81.30.1/24 dev eth2",
    )
    dexec(cids["Router-Config-Agent"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.81.10/24 dev eth0; ip route replace default via 172.16.81.1")
    dexec(cids["WAN-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.81.30.10/24 dev eth0; ip route replace default via 10.81.30.1")

    # Apply Mgmt-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "mgmt-firewall.sh"), f"{cids['Mgmt-FRR-FW']}:/etc/mgmt-firewall.sh"], check=True)
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # Stage Rego policies & hardened remediation config on Policy-Auditor
    dexec(cids["Policy-Auditor"], "mkdir -p /etc/conftest/policy")
    subprocess.run(["docker", "cp", str(CFG_DIR / "policy/network_security.rego"), f"{cids['Policy-Auditor']}:/etc/conftest/policy/network_security.rego"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "hardened_config.json"), f"{cids['Policy-Auditor']}:/etc/conftest/hardened_config.json"], check=True)

    # Start Router-Config-Agent (:8080) with non-compliant initial state
    dexec(cids["Router-Config-Agent"], "mkdir -p /var/lib/router-agent && killall python3 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "router_config_agent.py"), f"{cids['Router-Config-Agent']}:/usr/local/bin/router_config_agent.py"], check=True)
    dexec(
        cids["Router-Config-Agent"],
        "cat <<'EOF' > /var/lib/router-agent/running-config.json\n"
        '{"hostname":"Edge-Core-Router-81","asn":65181,"services":{"telnet":true,"snmpv3_authpriv":false},'
        '"ssh":{"password_auth":true,"pubkey_only":false,"allowed_cidrs":["0.0.0.0/0"]},'
        '"bgp":{"ttl_security":false,"neighbors":["10.200.81.2","10.200.81.3"]}}\n'
        "EOF\n"
        "chmod +x /usr/local/bin/router_config_agent.py && nohup python3 /usr/local/bin/router_config_agent.py >/var/log/router-agent.log 2>&1 </dev/null &",
    )
    for _ in range(20):
        rc, out = dexec(cids["Router-Config-Agent"], "curl -sf http://127.0.0.1:8080/health", check=False)
        if rc == 0 and "ok" in out:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("Router-Config-Agent failed /health check")

    print(f"[setup] OPA Conftest v{CONFTEST_VER} + Router-Config-Agent + Mgmt-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
