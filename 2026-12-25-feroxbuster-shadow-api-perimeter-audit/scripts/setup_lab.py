#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Feroxbuster v2.14.0, NGINX Phase 1 shadow APIs, Internal-DB, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-feroxbuster-shadow-api-perimeter-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent
FEROX_VERSION = os.environ.get("FEROX_VERSION", "v2.14.0")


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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Sec-Scanner", "Edge-FRR-FW", "DMZ-API-Gateway", "Internal-DB")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages & Feroxbuster v2.14.0 via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["DMZ-API-Gateway"], "eth1", "command -v nginx", "nginx")
    provision_pkgs(cids["Sec-Scanner"], "eth1", "command -v curl && command -v tar", "curl tar")
    chk_ferox = subprocess.run(["docker", "exec", cids["Sec-Scanner"], "sh", "-lc", "test -x /usr/local/bin/feroxbuster"], capture_output=True)
    if chk_ferox.returncode != 0:
        dexec(cids["Sec-Scanner"], "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["Sec-Scanner"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["Sec-Scanner"],
            f"mkdir -p /usr/local/bin /tmp/ferox && "
            f"curl -fsSL https://github.com/epi052/feroxbuster/releases/download/{FEROX_VERSION}/x86_64-linux-feroxbuster.tar.gz "
            f"| tar -xz -C /tmp/ferox && mv /tmp/ferox/feroxbuster /usr/local/bin/feroxbuster && "
            f"chmod +x /usr/local/bin/feroxbuster && rm -rf /tmp/ferox",
        )
    print("[setup] Feroxbuster, NGINX, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["DMZ-API-Gateway"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Sec-Scanner"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Internal-DB"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.68.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.68.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.68.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Sec-Scanner"],
        "ip addr flush dev eth0; ip addr add 10.68.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.68.10.1",
    )
    dexec(
        cids["DMZ-API-Gateway"],
        "ip addr flush dev eth0; ip addr add 172.16.68.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.68.1",
    )
    dexec(
        cids["Internal-DB"],
        "ip addr flush dev eth0; ip addr add 10.68.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.68.30.1",
    )

    # 4. Deploy Edge-FRR-FW policy & scanner wordlist
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    dcp(DEMO_DIR / "configs" / "wordlist.txt", cids["Sec-Scanner"], "/etc/ferox-wordlist.txt")

    # 5. Start Internal-DB TCP/5432 stub on 10.68.30.10:5432
    dexec(cids["Internal-DB"], "pkill -f '[d]b_stub.py' || true")
    dexec(
        cids["Internal-DB"],
        "cat <<'EOF' > /tmp/db_stub.py\n"
        "import socket\n"
        "s = socket.socket()\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "s.bind(('0.0.0.0', 5432))\n"
        "s.listen(16)\n"
        "while True:\n"
        "    c, _ = s.accept()\n"
        "    c.sendall(b'INTERNAL_DB_SECRET_67\\n')\n"
        "    c.close()\n"
        "EOF\n"
        "nohup python3 /tmp/db_stub.py >/dev/null 2>&1 </dev/null &",
    )

    # 6. Deploy Phase 1 exposed NGINX baseline on DMZ-API-Gateway
    dexec(cids["DMZ-API-Gateway"], "mkdir -p /var/www/api /run/nginx")
    dcp(DEMO_DIR / "configs" / "nginx-phase1-exposed.conf", cids["DMZ-API-Gateway"], "/etc/nginx/nginx-phase1-exposed.conf")
    dcp(DEMO_DIR / "configs" / "nginx-phase2-hardened.conf", cids["DMZ-API-Gateway"], "/etc/nginx/nginx-phase2-hardened.conf")
    dexec(
        cids["DMZ-API-Gateway"],
        "cp /etc/nginx/nginx-phase1-exposed.conf /etc/nginx/nginx.conf && "
        "(nginx -s stop 2>/dev/null || true) && sleep 0.5 && nginx",
    )

    ver = dexec(cids["Sec-Scanner"], "feroxbuster --version")
    print(f"[setup] {ver} + DMZ-API-Gateway Phase 1 exposed baseline live & air-gapped!")


if __name__ == "__main__":
    main()
