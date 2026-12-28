#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Nikto 2.6.1, NGINX vulnerable baseline, Internal-Vault, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nikto-dmz-web-misconfig-hardening-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent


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
    dexec(cid, f"ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Sec-Scanner", "Edge-FRR-FW", "DMZ-Web-Target", "Internal-Vault")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages & Nikto 2.6.1 via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["DMZ-Web-Target"], "eth1", "command -v nginx", "nginx")
    provision_pkgs(cids["Sec-Scanner"], "eth1", "test -f /opt/nikto/program/nikto.pl", "perl perl-xml-writer curl tar")
    chk_nikto = subprocess.run(["docker", "exec", cids["Sec-Scanner"], "sh", "-lc", "test -f /opt/nikto/program/nikto.pl"], capture_output=True)
    if chk_nikto.returncode != 0:
        dexec(cids["Sec-Scanner"], "ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["Sec-Scanner"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["Sec-Scanner"],
            "mkdir -p /opt && rm -rf /opt/nikto /tmp/nikto-main && "
            "curl -fsSL https://github.com/sullo/nikto/archive/refs/heads/main.tar.gz | tar -xz -C /tmp && "
            "mv /tmp/nikto-main /opt/nikto",
        )
    print("[setup] Nikto 2.6.1, NGINX, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["DMZ-Web-Target"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Sec-Scanner"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Internal-Vault"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.64.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.64.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.64.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Sec-Scanner"],
        "ip addr flush dev eth0; ip addr add 10.64.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.64.10.1",
    )
    dexec(
        cids["DMZ-Web-Target"],
        "ip addr flush dev eth0; ip addr add 172.16.64.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.64.1",
    )
    dexec(
        cids["Internal-Vault"],
        "ip addr flush dev eth0; ip addr add 10.64.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.64.30.1",
    )

    # 4. Deploy Edge-FRR-FW policy
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # 5. Start Internal-Vault service on 10.64.30.10:8200
    dexec(cids["Internal-Vault"], "pkill -f '[v]ault_srv.py' || true")
    dexec(
        cids["Internal-Vault"],
        "cat <<'EOF' > /tmp/vault_srv.py\n"
        "from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        b = b'INTERNAL_VAULT_SECRET_63\\n'\n"
        "        self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)\n"
        "    def log_message(self, *a): pass\n"
        "ThreadingHTTPServer(('0.0.0.0', 8200), H).serve_forever()\n"
        "EOF\n"
        "nohup python3 /tmp/vault_srv.py >/dev/null 2>&1 </dev/null &",
    )

    # 6. Populate DMZ web root & deploy Phase 1 vulnerable NGINX baseline
    dexec(
        cids["DMZ-Web-Target"],
        "mkdir -p /var/www/dmz/admin /run/nginx && "
        "printf '<h1>Corp DMZ Portal</h1>\\n' > /var/www/dmz/index.html && "
        "printf 'User-agent: *\\nDisallow: /admin/\\nDisallow: /backup.sql\\n' > /var/www/dmz/robots.txt && "
        "printf '-- simulated sql dump\\n' > /var/www/dmz/backup.sql && "
        "printf 'Admin Console\\n' > /var/www/dmz/admin/index.html",
    )
    dcp(DEMO_DIR / "configs" / "nginx-vulnerable.conf", cids["DMZ-Web-Target"], "/etc/nginx/nginx-vulnerable.conf")
    dcp(DEMO_DIR / "configs" / "nginx-hardened.conf", cids["DMZ-Web-Target"], "/etc/nginx/nginx-hardened.conf")
    dexec(cids["DMZ-Web-Target"], "cp /etc/nginx/nginx-vulnerable.conf /etc/nginx/nginx.conf && (nginx -s stop 2>/dev/null || true) && sleep 0.5 && nginx")

    ver = dexec(cids["Sec-Scanner"], "perl /opt/nikto/program/nikto.pl -Version 2>/dev/null | grep -m1 Nikto")
    print(f"[setup] {ver} + DMZ-Web-Target Phase 1 baseline live & air-gapped!")


if __name__ == "__main__":
    main()
