#!/usr/bin/env python3
"""Configure Mandatory Hairpin Firewall, Ed25519 AgentIdentity, AGT Governance Gateway, and Core-Router-API."""
import base64
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab"
)
PORTABLE_PY_DIR = pathlib.Path(os.environ.get("AGT_PY_DIR", "/opt/py312"))
AGT_SITE_PACKAGES = pathlib.Path(os.environ.get("AGT_SITE_PACKAGES", "/opt/agt-site-packages"))
ADMIN_KEY = os.environ.get("AGT_ADMIN_KEY", "agt-killswitch-lab-key")

DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS_DIR = DEMO_ROOT / "configs"

SIGNER_SCRIPT = r'''#!/usr/bin/env python3
import base64, json, sys, urllib.request, urllib.error
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

cfg = json.load(open("/etc/agt/agent_identity.json"))
priv = Ed25519PrivateKey.from_private_bytes(base64.b64decode(cfg["private_key_b64"]))
did = cfg["did"]
action = sys.argv[1]
prompt = sys.argv[2]
tamper = (len(sys.argv) > 3 and sys.argv[3] == "--tamper")
canonical = f"{did}|{action}|{prompt}".encode("utf-8")
sig = priv.sign(canonical if not tamper else b"forged-payload")
payload = {"agent_did": did, "action": action, "prompt": prompt, "signature_b64": base64.b64encode(sig).decode()}
req = urllib.request.Request(
    "http://10.176.20.10:8080/invoke",
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=5) as r:
        print(r.status)
        print(r.read().decode())
except urllib.error.HTTPError as e:
    print(e.code)
    print(e.read().decode())
'''


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid} failed ({res.returncode}): {res.stderr or res.stdout}")
    return (res.stdout + res.stderr).strip()


def dcp(src: pathlib.Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def wait_port(cid: str, host: str, port: int, py_bin: str = "python3", timeout: float = 20.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if subprocess.run(["docker", "exec", cid, py_bin, "-c", code], capture_output=True).returncode == 0:
            return
        time.sleep(0.3)
    raise RuntimeError(f"Timed out waiting for {host}:{port} on {cid}")


def main():
    if not (PORTABLE_PY_DIR / "bin" / "python3").exists() or not AGT_SITE_PACKAGES.exists():
        sys.exit(f"ERROR: Set AGT_PY_DIR and AGT_SITE_PACKAGES pointing to portable py312 and agent-governance-toolkit site-packages.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"].get("container_id") for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # 1. Configure FRR nodes & Mandatory Hairpin Firewall (DROP direct 10.176.10.0/24 -> 10.176.30.0/24!)
    ip_plan = {
        "Rogue-Unverified-Agent": [
            "ip addr flush dev eth0; ip addr add 10.176.10.20/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.176.10.1",
        ],
        "Edge-Firewall-FRR": [
            "ip addr flush dev eth0; ip addr add 10.176.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.176.20.1/24 dev eth1; ip link set eth1 up",
            "ip addr flush dev eth2; ip addr add 10.176.30.1/24 dev eth2; ip link set eth2 up",
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
            "iptables-nft -F FORWARD",
            "iptables-nft -P FORWARD ACCEPT",
            "iptables-nft -I FORWARD -s 10.176.10.0/24 -d 10.176.30.0/24 -j DROP",
        ],
        "Core-Router-API": [
            "ip addr flush dev eth0; ip addr add 10.176.30.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.176.30.1",
        ],
    }
    for name, cmds in ip_plan.items():
        dexec(nodes[name], " && ".join(cmds))

    # 2. Deploy Core-Router-API (:8000)
    dcp(CONFIGS_DIR / "core_router_api.py", nodes["Core-Router-API"], "/usr/local/bin/core_router_api.py")
    dexec(nodes["Core-Router-API"], "killall -9 python3 2>/dev/null || true", check=False)
    dexec(nodes["Core-Router-API"], "nohup python3 /usr/local/bin/core_router_api.py >/var/log/core-api.log 2>&1 &")
    wait_port(nodes["Core-Router-API"], "127.0.0.1", 8000)
    print("1. Configured Mandatory Hairpin Firewall (iptables-nft) and Core-Router-API (:8000).")

    # 3. Stage portable Python 3.12 + Microsoft Agent Governance Toolkit v4.1.0 onto both BIRD nodes
    for bname, bip in [("AI-NetOps-Agent", "10.176.10.10"), ("AGT-Governance-Gateway", "10.176.20.10")]:
        cid = nodes[bname]
        dexec(cid, f"ip addr replace {bip}/24 dev eth0 && ip link set eth0 up && ip route replace default via {bip.rsplit('.', 1)[0]}.1 && mkdir -p /opt /etc/agt")
        if subprocess.run(["docker", "exec", cid, "test", "-x", "/opt/py312/bin/python3"], capture_output=True).returncode != 0:
            dcp(PORTABLE_PY_DIR, cid, "/opt/py312")
        if subprocess.run(["docker", "exec", cid, "test", "-d", "/opt/agt-site-packages/agentmesh"], capture_output=True).returncode != 0:
            dcp(AGT_SITE_PACKAGES, cid, "/opt/agt-site-packages")

    # 4. Mint a real Microsoft AgentMesh Ed25519 AgentIdentity DID inside AGT-Governance-Gateway & provision keys
    mint_code = r'''
import base64, json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from agentmesh import AgentIdentity

ident = AgentIdentity.create(
    name="ai-netops-agent-1",
    sponsor="secops@corp.lab",
    capabilities=["netops:read_bgp", "netops:show_interfaces"],
)
priv = Ed25519PrivateKey.generate()
priv_raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
pub_raw = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
did = str(ident.did)

agent_file = {
    "did": did,
    "name": "ai-netops-agent-1",
    "capabilities": ["netops:read_bgp", "netops:show_interfaces"],
    "private_key_b64": base64.b64encode(priv_raw).decode(),
}
registry = {
    did: {
        "name": "ai-netops-agent-1",
        "sponsor": "secops@corp.lab",
        "capabilities": ["netops:read_bgp", "netops:show_interfaces"],
        "public_key_b64": base64.b64encode(pub_raw).decode(),
    }
}
open("/etc/agt/registered_agents.json", "w").write(json.dumps(registry, indent=2))
print(json.dumps(agent_file))
'''
    gw_cid = nodes["AGT-Governance-Gateway"]
    mint_res = subprocess.run(
        ["docker", "exec", gw_cid, "env", "PYTHONPATH=/opt/agt-site-packages", "/opt/py312/bin/python3", "-c", mint_code],
        capture_output=True, text=True, check=True,
    )
    agent_json = mint_res.stdout.strip()
    # Grab last JSON block (skipping any deprecation warnings)
    json_start = agent_json.index("{")
    agent_cfg_str = agent_json[json_start:]
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        (tdp / "agent_identity.json").write_text(agent_cfg_str)
        (tdp / "signed_invoke.py").write_text(SIGNER_SCRIPT)
        dcp(tdp / "agent_identity.json", nodes["AI-NetOps-Agent"], "/etc/agt/agent_identity.json")
        dcp(tdp / "signed_invoke.py", nodes["AI-NetOps-Agent"], "/usr/local/bin/signed_invoke.py")
        dexec(nodes["AI-NetOps-Agent"], "chmod +x /usr/local/bin/signed_invoke.py")

    # 5. Launch AGT-Governance-Gateway (:8080)
    dcp(CONFIGS_DIR / "agt_gateway.py", gw_cid, "/usr/local/bin/agt_gateway.py")
    dexec(gw_cid, "pkill -f agt_gateway.py 2>/dev/null || true", check=False)
    time.sleep(0.3)
    dexec(
        gw_cid,
        f"PYTHONPATH=/opt/agt-site-packages AGT_ADMIN_KEY={ADMIN_KEY} "
        "nohup /opt/py312/bin/python3 /usr/local/bin/agt_gateway.py >/var/log/agt-gateway.log 2>&1 &",
    )
    wait_port(gw_cid, "127.0.0.1", 8080, py_bin="/opt/py312/bin/python3")
    print("2. Minted AgentMesh Ed25519 DID and launched AGT-Governance-Gateway (:8080).")


if __name__ == "__main__":
    main()
