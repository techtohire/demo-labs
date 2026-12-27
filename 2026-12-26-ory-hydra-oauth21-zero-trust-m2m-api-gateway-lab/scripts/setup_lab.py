#!/usr/bin/env python3
"""Configure Admin-Plane Firewall, ory/hydra v26.2.0 (:4444/:4445), and Core-API-Resource-Server (:8080)."""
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
    "GNS3_PROJECT", "ag-demo-ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab"
)
HYDRA_BIN = pathlib.Path(os.environ.get("HYDRA_BIN", "/usr/local/bin/hydra"))
DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent

CORE_RESOURCE_API_PY = r'''#!/usr/bin/env python3
import http.server, json, urllib.parse, urllib.request

INTROSPECT_URL = "http://10.184.20.10:4445/admin/oauth2/introspect"
AUDIT_LOG = []

def introspect(token: str) -> dict:
    data = urllib.parse.urlencode({"token": token}).encode()
    req = urllib.request.Request(
        INTROSPECT_URL,
        data=data,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read().decode())

class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self, required_scope: str):
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Bearer "):
            return 401, {"error": "missing_bearer_token"}
        token = hdr.split(" ", 1)[1].strip()
        try:
            info = introspect(token)
        except Exception as e:
            return 502, {"error": f"introspect_failed: {e}"}
        if not info.get("active"):
            AUDIT_LOG.append({"path": self.path, "decision": "DENY_INACTIVE"})
            return 401, {"error": "token_inactive_or_revoked", "active": False}
        scopes = set(str(info.get("scope", "")).split())
        if required_scope not in scopes:
            AUDIT_LOG.append({"path": self.path, "sub": info.get("sub"), "decision": "DENY_SCOPE"})
            return 403, {"error": "insufficient_scope", "required": required_scope, "granted": sorted(scopes)}
        AUDIT_LOG.append({"path": self.path, "sub": info.get("sub"), "decision": "ALLOW"})
        return 200, info

    def do_GET(self):
        if self.path == "/audit":
            return self._send(200, {"events": AUDIT_LOG})
        if self.path == "/routes":
            code, res = self._auth("netops:read_routes")
            if code != 200:
                return self._send(code, res)
            return self._send(200, {"status": "ok", "subject": res.get("sub"), "routes": ["10.184.0.0/16 via core", "192.0.2.0/24 via bgp-65501"]})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/flush-bgp":
            code, res = self._auth("netops:flush_bgp")
            if code != 200:
                return self._send(code, res)
            return self._send(200, {"status": "bgp_flushed", "subject": res.get("sub")})
        return self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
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


def wait_port(cid: str, host: str, port: int, timeout: float = 20.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True).returncode == 0:
            return
        time.sleep(0.3)
    raise RuntimeError(f"Timed out waiting for {host}:{port}")


def main():
    if not HYDRA_BIN.exists():
        sys.exit(f"ERROR: hydra binary not found at {HYDRA_BIN}. Set HYDRA_BIN env var.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"].get("container_id") for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # 1. Configure L3 interfaces + Admin-Plane Lockdown on Edge-Firewall-FRR (DROP Client -> Hydra Admin :4445!)
    dexec(
        nodes["Edge-Firewall-FRR"],
        "ip addr flush dev eth0 && ip addr add 10.184.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr flush dev eth1 && ip addr add 10.184.20.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr flush dev eth2 && ip addr add 10.184.30.1/24 dev eth2 && ip link set eth2 up && "
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD ACCEPT && "
        "iptables-nft -A FORWARD -s 10.184.10.0/24 -d 10.184.20.10 -p tcp --dport 4445 -j DROP",
    )
    dexec(nodes["NetOps-M2M-Client"], "ip addr flush dev eth0 && ip addr add 10.184.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.184.10.1")
    dexec(nodes["Ory-Hydra-IdP"], "ip addr flush dev eth0 && ip addr add 10.184.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.184.20.1")
    dexec(nodes["Core-API-Resource-Server"], "ip addr flush dev eth0 && ip addr add 10.184.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.184.30.1")

    # 2. Deploy Ory Hydra v26.2.0 (SQLite/memory) onto Ory-Hydra-IdP (BIRD - LabForge)
    hydra_cid = nodes["Ory-Hydra-IdP"]
    dexec(hydra_cid, "ip addr replace 10.184.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.184.20.1")
    subprocess.run(["docker", "cp", str(HYDRA_BIN), f"{hydra_cid}:/usr/local/bin/hydra"], check=True)
    subprocess.run(["docker", "cp", str(DEMO_ROOT / "configs" / "hydra.yml"), f"{hydra_cid}:/etc/hydra.yml"], check=True)
    dexec(hydra_cid, "chmod +x /usr/local/bin/hydra && pkill -x hydra 2>/dev/null || true", check=False)
    dexec(hydra_cid, "nohup /usr/local/bin/hydra serve all --dev --sqa-opt-out -c /etc/hydra.yml >/var/log/hydra.log 2>&1 &")
    deadline = time.time() + 20.0
    while time.time() < deadline:
        r1 = subprocess.run(["docker", "exec", hydra_cid, "curl", "-sf", "http://127.0.0.1:4444/health/ready"], capture_output=True)
        r2 = subprocess.run(["docker", "exec", hydra_cid, "curl", "-sf", "http://127.0.0.1:4445/health/ready"], capture_output=True)
        if r1.returncode == 0 and r2.returncode == 0:
            break
        time.sleep(0.4)
    else:
        raise RuntimeError(f"Hydra failed to become ready:\n{dexec(hydra_cid, 'cat /var/log/hydra.log', check=False)}")

    # Register read-only NetOps M2M OAuth 2.1 client directly on Ory-Hydra-IdP Admin API
    dexec(
        hydra_cid,
        "/usr/local/bin/hydra create oauth2-client "
        "--endpoint http://127.0.0.1:4445 "
        "--id netops-ro-bot --secret netops-ro-lab-secret "
        "--grant-type client_credentials "
        "--scope netops:read_routes "
        "--token-endpoint-auth-method client_secret_post "
        "--format json >/var/log/hydra-client.json",
    )

    # 3. Deploy Core-API-Resource-Server (:8080)
    core_cid = nodes["Core-API-Resource-Server"]
    dcp_text(CORE_RESOURCE_API_PY, core_cid, "/usr/local/bin/core_api.py")
    dexec(core_cid, "killall -9 python3 2>/dev/null || true", check=False)
    dexec(core_cid, "nohup python3 /usr/local/bin/core_api.py >/var/log/core-api.log 2>&1 &")
    wait_port(core_cid, "127.0.0.1", 8080)
    print("1. Configured Edge-Firewall Admin-Plane Isolation, Ory Hydra v26.2.0 (:4444/:4445), and Core-API-Resource-Server (:8080).")


if __name__ == "__main__":
    main()
