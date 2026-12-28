#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Anchore Syft v1.58.0, release bundles, Release-Gate-Hub, and Edge-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-syft-sbom-supply-chain-gate")
SYFT_VERSION = os.environ.get("SYFT_VERSION", "1.58.0")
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

    # Idempotent node start (avoid 409 Conflict when partially started)
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started" and n.get("node_type") in ("docker", "nat", "ethernet_switch"):
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(2.0)

    cids = {k: wait_container(pid, k) for k in ("Build-Runner", "Edge-FRR-FW", "Release-Gate-Hub", "WAN-Untrusted")}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    # Configure temporary OOB DHCP on provisioning adapters & install dependencies
    oob_if = {"Build-Runner": "eth1", "Edge-FRR-FW": "eth3", "Release-Gate-Hub": "eth1", "WAN-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    # Install tools on each node
    syft_url = f"https://github.com/anchore/syft/releases/download/v{SYFT_VERSION}/syft_{SYFT_VERSION}_linux_amd64.tar.gz"
    dexec(
        cids["Build-Runner"],
        "apk add --no-cache curl tar python3 ca-certificates >/dev/null && "
        f"if [ ! -x /usr/local/bin/syft ]; then curl -sSL '{syft_url}' -o /tmp/syft.tar.gz && tar -xzf /tmp/syft.tar.gz -C /usr/local/bin syft && chmod +x /usr/local/bin/syft && rm -f /tmp/syft.tar.gz; fi && "
        "syft version | head -n 4",
    )
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["Release-Gate-Hub"], "apk add --no-cache python3 curl >/dev/null")
    dexec(cids["WAN-Untrusted"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    print(f"[setup] Anchore Syft v{SYFT_VERSION}, Python3, iptables-nft, tcpdump, and curl provisioned cleanly.")

    # Air-gap lab: remove temporary OOB NAT/Switch nodes & flush OOB interfaces
    all_nodes = api("GET", f"/v2/projects/{pid}/nodes")
    for n in all_nodes:
        if n["name"] in ("OOB-Switch", "OOB-SW", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure strict 3-zone L3 addressing
    dexec(cids["Build-Runner"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.77.10.10/24 dev eth0; ip route replace default via 10.77.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.77.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.77.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.77.30.1/24 dev eth2",
    )
    dexec(cids["Release-Gate-Hub"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.77.10/24 dev eth0; ip route replace default via 172.16.77.1")
    dexec(cids["WAN-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.77.30.10/24 dev eth0; ip route replace default via 10.77.30.1")

    # Deploy firewall script to Edge-FRR-FW
    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # Deploy Release-Gate-Hub policy & HTTP gate daemon
    dexec(cids["Release-Gate-Hub"], "mkdir -p /etc/sbom-gate /var/log && rm -f /var/log/sbom-gate-ledger.jsonl")
    subprocess.run(["docker", "cp", str(CFG_DIR / "policy.json"), f"{cids['Release-Gate-Hub']}:/etc/sbom-gate/policy.json"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "release_gate_server.py"), f"{cids['Release-Gate-Hub']}:/usr/local/bin/release_gate_server.py"], check=True)
    dexec(cids["Release-Gate-Hub"], "killall python3 2>/dev/null || true", check=False)
    dexec(cids["Release-Gate-Hub"], "chmod +x /usr/local/bin/release_gate_server.py && nohup python3 /usr/local/bin/release_gate_server.py >/var/log/sbom-gate.log 2>&1 </dev/null &")

    # Wait for Release-Gate-Hub /health
    for _ in range(20):
        rc, out = dexec(cids["Release-Gate-Hub"], "curl -sf http://127.0.0.1:8080/health", check=False)
        if rc == 0 and "ok" in out:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("Release-Gate-Hub failed to answer /health on :8080")

    # Deploy submit_sbom.py & two realistic Python application build directories onto Build-Runner
    subprocess.run(["docker", "cp", str(CFG_DIR / "submit_sbom.py"), f"{cids['Build-Runner']}:/usr/local/bin/submit_sbom.py"], check=True)
    dexec(
        cids["Build-Runner"],
        "chmod +x /usr/local/bin/submit_sbom.py && mkdir -p /opt/builds/release-v1-uncompliant /opt/builds/release-v2-hardened && "
        "cat <<'EOF' > /opt/builds/release-v1-uncompliant/requirements.txt\n"
        "Flask==3.0.3\n"
        "requests==2.32.3\n"
        "cryptography==43.0.1\n"
        "PyYAML==3.13\n"
        "EOF\n"
        "cat <<'EOF' > /opt/builds/release-v2-hardened/requirements.txt\n"
        "Flask==3.0.3\n"
        "requests==2.32.3\n"
        "cryptography==43.0.1\n"
        "PyYAML==6.0.2\n"
        "EOF",
    )
    print(f"[setup] Anchore Syft v{SYFT_VERSION} + Release-Gate-Hub + 3-zone Edge-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
