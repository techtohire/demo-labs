#!/usr/bin/env python3
"""Configure Hairpin Firewall, IBM/mcp-context-forge v1.1.4 (:4444), and Core-BGP-REST-API (:8000)."""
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
    "GNS3_PROJECT", "ag-demo-ibm-mcp-context-forge-ai-netops-gateway-lab"
)
PORTABLE_PY_DIR = pathlib.Path(os.environ.get("PORTABLE_PY_DIR", "/opt/py312"))
MCPGW_SITE_PACKAGES = pathlib.Path(os.environ.get("MCPGW_SITE_PACKAGES", "/opt/ibm-mcpgw/site-packages"))
DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent

CORE_BGP_API_PY = r'''#!/usr/bin/env python3
import http.server, json

CALLS = []

class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/ledger":
            return self._send(200, {"executed_count": len(CALLS), "calls": CALLS})
        if self.path.startswith("/bgp/summary"):
            CALLS.append({"client_ip": self.client_address[0], "path": self.path})
            return self._send(200, {
                "router": "Core-BGP-R1",
                "asn": 65501,
                "peers": [
                    {"peer": "10.185.30.1", "asn": 65500, "state": "Established", "prefixes": 42},
                    {"peer": "198.51.100.1", "asn": 64512, "state": "Established", "prefixes": 18},
                ],
                "served_via_mcp": True,
            })
        return self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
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


def dcp_text(content: str, cid: str, dst: str):
    with tempfile.NamedTemporaryFile("w", delete=False) as tf:
        tf.write(content)
        tp = pathlib.Path(tf.name)
    try:
        subprocess.run(["docker", "cp", str(tp), f"{cid}:{dst}"], check=True)
    finally:
        tp.unlink(missing_ok=True)


def wait_port_py(cid: str, pybin: str, host: str, port: int, timeout: float = 30.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if subprocess.run(["docker", "exec", cid, pybin, "-c", code], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {host}:{port}")


def main():
    if not (PORTABLE_PY_DIR / "bin" / "python3").exists():
        sys.exit(f"ERROR: Portable Python 3.12 not found at {PORTABLE_PY_DIR}.")
    if not (MCPGW_SITE_PACKAGES / "mcpgateway").exists():
        sys.exit(f"ERROR: IBM mcpgateway packages not found at {MCPGW_SITE_PACKAGES}.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"].get("container_id") for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # 1. Configure L3 interfaces + Mandatory Hairpin Firewall (DROP AI Agent 10.185.10.0/24 -> Core 10.185.30.0/24!)
    dexec(
        nodes["Edge-Firewall-FRR"],
        "ip addr flush dev eth0 && ip addr add 10.185.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr flush dev eth1 && ip addr add 10.185.20.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr flush dev eth2 && ip addr add 10.185.30.1/24 dev eth2 && ip link set eth2 up && "
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD ACCEPT && "
        "iptables-nft -A FORWARD -s 10.185.10.0/24 -d 10.185.30.0/24 -j DROP",
    )
    dexec(nodes["AI-NetOps-Client"], "ip addr flush dev eth0 && ip addr add 10.185.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.185.10.1")
    dexec(nodes["IBM-MCP-Context-Forge"], "ip addr replace 10.185.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.185.20.1")
    dexec(nodes["Core-BGP-REST-API"], "ip addr flush dev eth0 && ip addr add 10.185.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.185.30.1")

    # 2. Deploy Core-BGP-REST-API (:8000)
    core_cid = nodes["Core-BGP-REST-API"]
    dcp_text(CORE_BGP_API_PY, core_cid, "/usr/local/bin/core_bgp_api.py")
    dexec(core_cid, "killall -9 python3 2>/dev/null || true", check=False)
    dexec(core_cid, "nohup python3 /usr/local/bin/core_bgp_api.py >/var/log/core-bgp.log 2>&1 &")
    wait_port_py(core_cid, "python3", "127.0.0.1", 8000)

    # 3. Deploy Portable Python 3.12 + real IBM/mcp-context-forge v1.1.4 (:4444)
    gw_cid = nodes["IBM-MCP-Context-Forge"]
    dexec(gw_cid, "pkill -f '[u]vicorn' 2>/dev/null || true", check=False)
    dexec(gw_cid, "rm -rf /var/lib/mcpgateway /opt/ibm-mcpgw && mkdir -p /var/lib/mcpgateway /opt/ibm-mcpgw")
    subprocess.run(["docker", "cp", str(PORTABLE_PY_DIR), f"{gw_cid}:/opt/py312"], check=True)
    subprocess.run(["docker", "cp", str(MCPGW_SITE_PACKAGES), f"{gw_cid}:/opt/ibm-mcpgw/site-packages"], check=True)
    subprocess.run(["docker", "cp", str(DEMO_ROOT / "configs" / "mcpgateway.env"), f"{gw_cid}:/etc/mcpgateway.env"], check=True)

    launch_sh = """#!/bin/sh
set -a
. /etc/mcpgateway.env
set +a
export PYTHONPATH=/opt/ibm-mcpgw/site-packages
exec /opt/py312/bin/python3 -m uvicorn mcpgateway.main:app --host 0.0.0.0 --port 4444
"""
    dcp_text(launch_sh, gw_cid, "/usr/local/bin/start_mcpgw.sh")
    dexec(gw_cid, "chmod +x /usr/local/bin/start_mcpgw.sh && nohup /usr/local/bin/start_mcpgw.sh >/var/log/mcpgateway.log 2>&1 &")

    deadline = time.time() + 45.0
    while time.time() < deadline:
        r = subprocess.run(["docker", "exec", gw_cid, "curl", "-sf", "http://127.0.0.1:4444/health"], capture_output=True)
        if r.returncode == 0:
            break
        time.sleep(0.6)
    else:
        raise RuntimeError(f"IBM MCP Context Forge failed to start:\n{dexec(gw_cid, 'tail -n 40 /var/log/mcpgateway.log', check=False)}")

    # Mint admin JWT via upstream mcpgateway.utils.create_jwt_token and save to /var/lib/mcpgateway/admin.jwt
    mint_cmd = (
        "sh -c 'set -a; . /etc/mcpgateway.env; set +a; "
        "PYTHONPATH=/opt/ibm-mcpgw/site-packages /opt/py312/bin/python3 -c \""
        "from mcpgateway.config import settings; "
        "from mcpgateway.utils.create_jwt_token import _create_jwt_token; "
        "print(_create_jwt_token({\\\"sub\\\": settings.platform_admin_email, \\\"is_admin\\\": True}, secret=settings.jwt_secret_key.get_secret_value()))"
        "\" > /var/lib/mcpgateway/admin.jwt'"
    )
    dexec(gw_cid, mint_cmd)
    print("1. Configured Hairpin Firewall, Core-BGP-REST-API (:8000), and real IBM/mcp-context-forge v1.1.4 (:4444) with JWT auth.")


if __name__ == "__main__":
    main()
