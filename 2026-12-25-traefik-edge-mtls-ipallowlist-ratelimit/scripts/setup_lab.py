#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Traefik v3.8.3, lab mTLS PKI, Backend-API, anti-bypass FW, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-traefik-edge-mtls-ipallowlist-ratelimit")
DEMO_DIR = Path(__file__).resolve().parent.parent
TRAEFIK_VERSION = os.environ.get("TRAEFIK_VERSION", "v3.8.3")


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid[:12]} failed ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}")
    return (res.stdout + res.stderr).strip()


def dcp(src: Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def provision_pkgs(cid: str, oob_iface: str, sentinel: str, pkgs: str):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", sentinel], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip route del default 2>/dev/null || true; ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Client", "Guest-Untrusted", "Traefik-Edge-GW", "Backend-API")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages & Traefik v3.8.3 via temporary OOB NAT
    provision_pkgs(cids["Traefik-Edge-GW"], "eth3", "command -v tcpdump && command -v openssl && command -v curl && command -v tar", "tcpdump openssl curl tar")
    provision_pkgs(cids["Corp-Client"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["Guest-Untrusted"], "eth1", "command -v curl", "curl")

    chk_tr = subprocess.run(["docker", "exec", cids["Traefik-Edge-GW"], "sh", "-lc", "test -x /usr/local/bin/traefik"], capture_output=True)
    if chk_tr.returncode != 0:
        dexec(cids["Traefik-Edge-GW"], "ip route del default 2>/dev/null || true; ip link set eth3 up && udhcpc -i eth3 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["Traefik-Edge-GW"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["Traefik-Edge-GW"],
            f"mkdir -p /usr/local/bin /tmp/tr-dl && "
            f"curl -fsSL https://github.com/traefik/traefik/releases/download/{TRAEFIK_VERSION}/traefik_{TRAEFIK_VERSION}_linux_amd64.tar.gz "
            f"| tar -xz -C /tmp/tr-dl && mv /tmp/tr-dl/traefik /usr/local/bin/traefik && "
            f"chmod +x /usr/local/bin/traefik && rm -rf /tmp/tr-dl",
        )
    print("[setup] Traefik v3.8.3, OpenSSL, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Traefik-Edge-GW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["Corp-Client"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Guest-Untrusted"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Backend-API"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Traefik-Edge-GW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.70.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.70.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.70.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Corp-Client"],
        "ip addr flush dev eth0; ip addr add 10.70.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.70.10.1",
    )
    dexec(
        cids["Backend-API"],
        "ip addr flush dev eth0; ip addr add 172.16.70.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.70.1",
    )
    dexec(
        cids["Guest-Untrusted"],
        "ip addr flush dev eth0; ip addr add 10.70.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.70.30.1",
    )

    # 4. Generate Lab CA, Server cert (SANs 10.70.10.1 & 10.70.30.1), and Client cert on Traefik-Edge-GW
    dexec(
        cids["Traefik-Edge-GW"],
        "mkdir -p /etc/traefik/certs && cd /etc/traefik/certs && "
        "openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.crt -days 365 -subj '/CN=LabZeroTrustCA' 2>/dev/null && "
        "cat <<'EOF' > srv.ext\nsubjectAltName=IP:10.70.10.1,IP:10.70.30.1,DNS:api.corp.lab\nextendedKeyUsage=serverAuth\nEOF\n"
        "openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj '/CN=api.corp.lab' 2>/dev/null && "
        "openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 365 -extfile srv.ext 2>/dev/null && "
        "cat <<'EOF' > cli.ext\nextendedKeyUsage=clientAuth\nEOF\n"
        "openssl req -newkey rsa:2048 -nodes -keyout client.key -out client.csr -subj '/CN=corp-workstation' 2>/dev/null && "
        "openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out client.crt -days 365 -extfile cli.ext 2>/dev/null",
    )

    # Distribute CA + client cert to Corp-Client and Guest-Untrusted (to prove IPAllowList blocks Guest EVEN with a valid cert!)
    for fname in ("ca.crt", "client.crt", "client.key"):
        content = dexec(cids["Traefik-Edge-GW"], f"cat /etc/traefik/certs/{fname}")
        for target in ("Corp-Client", "Guest-Untrusted"):
            dexec(cids[target], f"mkdir -p /etc/lab-certs && cat <<'EOF' > /etc/lab-certs/{fname}\n{content}\nEOF")

    # 5. Deploy Anti-Bypass Firewall & Traefik configs
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Traefik-Edge-GW"], "/etc/edge-firewall.sh")
    dexec(cids["Traefik-Edge-GW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    dcp(DEMO_DIR / "configs" / "traefik-static.yml", cids["Traefik-Edge-GW"], "/etc/traefik/traefik-static.yml")
    dcp(DEMO_DIR / "configs" / "traefik-dynamic.yml", cids["Traefik-Edge-GW"], "/etc/traefik/traefik-dynamic.yml")

    # 6. Start Backend-API on 172.16.70.10:8080
    dexec(cids["Backend-API"], "pkill -f '[b]ackend_api.py' || true")
    dexec(
        cids["Backend-API"],
        "cat <<'EOF' > /tmp/backend_api.py\n"
        "from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        xff = self.headers.get('X-Forwarded-For', 'direct')\n"
        "        b = f'{{\"backend\":\"TRAEFIK_PROTECTED_BACKEND_69\",\"path\":\"{self.path}\",\"xff\":\"{xff}\"}}\\n'.encode()\n"
        "        self.send_response(200)\n"
        "        self.send_header('Content-Type', 'application/json')\n"
        "        self.send_header('Content-Length', str(len(b)))\n"
        "        self.end_headers()\n"
        "        self.wfile.write(b)\n"
        "    def log_message(self, *a): pass\n"
        "s = ThreadingHTTPServer(('0.0.0.0', 8080), H)\n"
        "s.allow_reuse_address = True\n"
        "s.serve_forever()\n"
        "EOF\n"
        "nohup python3 /tmp/backend_api.py >/dev/null 2>&1 </dev/null &",
    )

    # 7. Start Traefik v3.8.3 on Traefik-Edge-GW (:443)
    dexec(cids["Traefik-Edge-GW"], "killall -9 traefik 2>/dev/null || true; sleep 0.3")
    dexec(cids["Traefik-Edge-GW"], "nohup /usr/local/bin/traefik --configFile=/etc/traefik/traefik-static.yml >/tmp/traefik.log 2>&1 </dev/null &")
    time.sleep(2.0)

    ver = dexec(cids["Traefik-Edge-GW"], "/usr/local/bin/traefik version | head -n1")
    print(f"[setup] Traefik {ver} + mTLS PKI + Backend-API live & air-gapped!")


if __name__ == "__main__":
    main()
