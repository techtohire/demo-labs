#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Sigstore Cosign v3.1.7, Split Keypair & Air-Gapped Verification Gate."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-cosign-supply-chain-blob-signing-gate")
COSIGN_VERSION = os.environ.get("COSIGN_VERSION", "v3.1.7")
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

    names = ("Build-Signer", "Edge-FRR-FW", "Prod-Verifier-Hub", "WAN-Untrusted")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Build-Signer": "eth1", "Edge-FRR-FW": "eth3", "Prod-Verifier-Hub": "eth1", "WAN-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    url = f"https://github.com/sigstore/cosign/releases/download/{COSIGN_VERSION}/cosign-linux-amd64"
    for target in ("Build-Signer", "Prod-Verifier-Hub"):
        dexec(cids[target], f"apk add --no-cache python3 curl >/dev/null && wget -qO /usr/local/bin/cosign {url} && chmod +x /usr/local/bin/cosign")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["WAN-Untrusted"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    print(f"[setup] Sigstore Cosign {COSIGN_VERSION}, Python3, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 3 routed zones
    dexec(cids["Build-Signer"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.85.10.10/24 dev eth0; ip route replace default via 10.85.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.85.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.85.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.85.30.1/24 dev eth2",
    )
    dexec(cids["Prod-Verifier-Hub"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.85.10/24 dev eth0; ip route replace default via 172.16.85.1")
    dexec(cids["WAN-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.85.30.10/24 dev eth0; ip route replace default via 10.85.30.1")

    # Apply Edge-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # Generate ECDSA P-256 keypair & offline signing-config ONLY on Build-Signer; distribute ONLY cosign.pub to Prod-Verifier-Hub!
    dexec(
        cids["Build-Signer"],
        "mkdir -p /etc/cosign && cd /etc/cosign && rm -f cosign.key cosign.pub signing-config.json && "
        "COSIGN_PASSWORD=LabSignPass2026 cosign generate-key-pair && cosign signing-config create --out /etc/cosign/signing-config.json",
    )
    _, pub_pem = dexec(cids["Build-Signer"], "cat /etc/cosign/cosign.pub")
    dexec(cids["Prod-Verifier-Hub"], f"mkdir -p /etc/cosign && rm -f /etc/cosign/cosign.key && cat <<'EOF' >/etc/cosign/cosign.pub\n{pub_pem}\nEOF")

    # Deploy sign/submit client & verifier gate server
    subprocess.run(["docker", "cp", str(CFG_DIR / "sign_and_submit.py"), f"{cids['Build-Signer']}:/usr/local/bin/sign_and_submit.py"], check=True)
    dexec(cids["Build-Signer"], "chmod +x /usr/local/bin/sign_and_submit.py")

    dexec(cids["Prod-Verifier-Hub"], "killall python3 2>/dev/null || true; rm -f /var/log/cosign-gate-ledger.jsonl", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "verifier_gate_server.py"), f"{cids['Prod-Verifier-Hub']}:/usr/local/bin/verifier_gate_server.py"], check=True)
    dexec(cids["Prod-Verifier-Hub"], "chmod +x /usr/local/bin/verifier_gate_server.py && nohup python3 /usr/local/bin/verifier_gate_server.py >/var/log/cosign-gate.log 2>&1 </dev/null &")
    time.sleep(1.5)
    print(f"[setup] Cosign {COSIGN_VERSION} Split-Key Air-Gapped Gate live (private key ONLY on Build-Signer, public key ONLY on Prod-Verifier-Hub)!")


if __name__ == "__main__":
    main()
