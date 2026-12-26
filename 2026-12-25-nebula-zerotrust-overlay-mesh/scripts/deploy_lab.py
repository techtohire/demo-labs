#!/usr/bin/env python3
"""Deploy ISP-Core WAN routing, Slack Nebula v1.12.0 binaries, Ed25519 PKI certs, and Zero-Trust mesh.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nebula-zerotrust-overlay-mesh")
NEBULA_URL = "https://github.com/slackhq/nebula/releases/download/v1.12.0/nebula-linux-amd64.tar.gz"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api_get(path: str):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}", data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def get_nodes():
    projects = api_get("/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found. Run scripts/build_gns3_lab.py first.")
    nodes = api_get(f"/v2/projects/{proj['project_id']}/nodes")
    return proj["project_id"], {n["name"]: n for n in nodes}


def dexec(cid: str, cmd: str, check: bool = True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stderr}")
    return res


def dwrite_bytes(cid: str, data: bytes, remote_path: str):
    res = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", f"cat > '{remote_path}'"],
        input=data,
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"dwrite {remote_path} failed: {res.stderr.decode()}")


def dread_bytes(cid: str, remote_path: str) -> bytes:
    res = subprocess.run(["docker", "exec", cid, "cat", remote_path], capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"dread {remote_path} failed: {res.stderr.decode()}")
    return res.stdout


def start_overlay_http(cid: str, bind_ip: str, port: int, banner: str):
    py = (
        "import http.server, json, socketserver\n"
        "class H(http.server.BaseHTTPRequestHandler):\n"
        "  def do_GET(self):\n"
        f"    b=json.dumps({{'service':{banner!r},'overlay_ip':{bind_ip!r},'peer':self.client_address[0]}}).encode()\n"
        "    self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)\n"
        "  def log_message(self, *a): pass\n"
        "socketserver.TCPServer.allow_reuse_address = True\n"
        f"socketserver.TCPServer(({bind_ip!r}, {port}), H).serve_forever()\n"
    )
    dexec(cid, f"pkill -f '/root/svc_{port}.py' || true", check=False)
    dwrite_bytes(cid, py.encode(), f"/root/svc_{port}.py")
    dexec(cid, f"nohup python3 /root/svc_{port}.py >/var/log/svc_{port}.log 2>&1 &")


def main():
    pid, nodes = get_nodes()
    print(f"[+] Deploying Demo 5 (Slack Nebula v1.12.0) to {PROJECT_NAME} ({pid})")

    # 1. Configure ISP-Core untrusted WAN router
    isp = nodes["ISP-Core"]
    cid_isp = isp["properties"]["container_id"]
    print("[+] Configuring ISP-Core untrusted WAN router (4 public RFC 5737/2544 WAN subnets)...")
    dwrite_bytes(cid_isp, (CONFIGS / "ISP-Core-frr.conf").read_bytes(), "/etc/frr/frr.conf")
    dexec(cid_isp, "chown frr:frr /etc/frr/frr.conf && chmod 640 /etc/frr/frr.conf")
    api_post(f"/v2/projects/{pid}/nodes/{isp['node_id']}/stop", {})
    time.sleep(1)
    api_post(f"/v2/projects/{pid}/nodes/{isp['node_id']}/start", {})
    time.sleep(4)
    dexec(cid_isp, "sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true")

    # 2. Configure WAN underlay IPs on all 4 Nebula endpoints
    wan_map = {
        "Lighthouse":    ("198.51.100.10/24", "198.51.100.1"),
        "App-Web":       ("203.0.113.10/24",  "203.0.113.1"),
        "DB-Vault":      ("192.0.2.10/24",    "192.0.2.1"),
        "Contractor-VM": ("198.18.0.10/24",   "198.18.0.1"),
    }
    for name, (cidr, gw) in wan_map.items():
        cid = nodes[name]["properties"]["container_id"]
        print(f"[+] Configuring WAN underlay on {name} ({cidr}, gw {gw})...")
        dexec(cid, f"ip addr flush dev eth0 && ip addr add {cidr} dev eth0 && ip link set eth0 up && ip route replace default via {gw}")

    # 3. Download Nebula v1.12.0 on Lighthouse via OOB-NAT, generate Ed25519 CA & signed node certs
    cid_lh = nodes["Lighthouse"]["properties"]["container_id"]
    has_nebula = dexec(cid_lh, "test -x /usr/local/bin/nebula && test -x /usr/local/bin/nebula-cert", check=False).returncode == 0
    if not has_nebula:
        print("[+] Downloading Slack Nebula v1.12.0 inside Lighthouse via OOB-NAT...")
        dexec(cid_lh, "ip route del default 2>/dev/null || true", check=False)
        dexec(cid_lh, "ip link set eth1 up && udhcpc -i eth1 -q -n -t 8 >/dev/null")
        dexec(cid_lh, "apk update >/dev/null && apk add --no-cache curl ca-certificates >/dev/null")
        dexec(cid_lh, f"curl -sSL '{NEBULA_URL}' -o /tmp/nebula.tar.gz && tar -xzf /tmp/nebula.tar.gz -C /usr/local/bin && chmod +x /usr/local/bin/nebula /usr/local/bin/nebula-cert && rm -f /tmp/nebula.tar.gz")
    # Remove OOB-NAT default route and restore WAN default via ISP-Core
    dexec(cid_lh, "ip route del default dev eth1 2>/dev/null || true && ip route replace default via 198.51.100.1 dev eth0")

    ver = dexec(cid_lh, "/usr/local/bin/nebula -version").stdout.strip()
    print(f"    {ver}")

    # Generate private Ed25519 CA & sign all 4 node certificates with cryptographic group claims
    print("[+] Minting Ed25519 Nebula CA and signing identity-grouped node certificates...")
    dexec(cid_lh, "rm -rf /etc/nebula && mkdir -p /etc/nebula && cd /etc/nebula && "
          "/usr/local/bin/nebula-cert ca -name 'LabZeroTrustCA' && "
          "/usr/local/bin/nebula-cert sign -name 'lighthouse' -ip '10.200.0.1/24' -groups 'lighthouse' && "
          "/usr/local/bin/nebula-cert sign -name 'app-web' -ip '10.200.0.10/24' -groups 'web' && "
          "/usr/local/bin/nebula-cert sign -name 'db-vault' -ip '10.200.0.20/24' -groups 'db' && "
          "/usr/local/bin/nebula-cert sign -name 'contractor' -ip '10.200.0.30/24' -groups 'contractor'")

    # Distribute nebula binary + node-specific certs & configs to all 4 peers
    nebula_bin = dread_bytes(cid_lh, "/usr/local/bin/nebula")
    ca_crt = dread_bytes(cid_lh, "/etc/nebula/ca.crt")

    peer_specs = [
        ("Lighthouse",    "lighthouse", "nebula-lighthouse.yaml"),
        ("App-Web",       "app-web",    "nebula-app-web.yaml"),
        ("DB-Vault",      "db-vault",   "nebula-db-vault.yaml"),
        ("Contractor-VM", "contractor", "nebula-contractor.yaml"),
    ]
    for node_name, cert_base, cfg_name in peer_specs:
        cid = nodes[node_name]["properties"]["container_id"]
        if node_name != "Lighthouse":
            dexec(cid, "mkdir -p /usr/local/bin /etc/nebula")
            dwrite_bytes(cid, nebula_bin, "/usr/local/bin/nebula")
            dexec(cid, "chmod +x /usr/local/bin/nebula")
            dwrite_bytes(cid, ca_crt, "/etc/nebula/ca.crt")
            dwrite_bytes(cid, dread_bytes(cid_lh, f"/etc/nebula/{cert_base}.crt"), f"/etc/nebula/{cert_base}.crt")
            dwrite_bytes(cid, dread_bytes(cid_lh, f"/etc/nebula/{cert_base}.key"), f"/etc/nebula/{cert_base}.key")
        dwrite_bytes(cid, (CONFIGS / cfg_name).read_bytes(), "/etc/nebula/config.yaml")
        dexec(cid, "pkill -x nebula || true; sleep 0.5; nohup /usr/local/bin/nebula -config /etc/nebula/config.yaml >/var/log/nebula.log 2>&1 &")
        print(f"    [+] Started Nebula overlay daemon on {node_name} (cert={cert_base})")

    print("[+] Waiting 5s for Nebula TUN interfaces & Lighthouse registration...")
    time.sleep(5)

    # Start overlay-only application services (bound strictly to Nebula 10.200.0.x overlay IPs!)
    start_overlay_http(nodes["App-Web"]["properties"]["container_id"],  "10.200.0.10", 8080, "app-web-portal")
    start_overlay_http(nodes["DB-Vault"]["properties"]["container_id"], "10.200.0.20", 5432, "db-vault-sensitive-store")
    print("[OK] Demo 5 Nebula Zero-Trust Overlay Mesh deployed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
