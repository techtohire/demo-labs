#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Authelia v4.39.28, NGINX HTTPS forward-auth, Internal-App, and Edge-FRR-FW."""
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-authelia-zerotrust-forward-auth-edge")
AUTHELIA_VER = os.environ.get("AUTHELIA_VERSION", "4.39.28")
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

    names = ("Corp-Client", "Edge-FRR-FW", "Auth-Edge-Gateway", "Internal-App", "WAN-Untrusted")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Corp-Client": "eth1", "Edge-FRR-FW": "eth4", "Auth-Edge-Gateway": "eth1", "Internal-App": "eth1", "WAN-Untrusted": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    auth_url = f"https://github.com/authelia/authelia/releases/download/v{AUTHELIA_VER}/authelia-v{AUTHELIA_VER}-linux-amd64-musl.tar.gz"
    dexec(
        cids["Auth-Edge-Gateway"],
        "apk add --no-cache curl tar ca-certificates nginx openssl >/dev/null && "
        f"if [ ! -x /usr/local/bin/authelia ]; then curl -sSL '{auth_url}' -o /tmp/authelia.tar.gz && tar -xzf /tmp/authelia.tar.gz -C /usr/local/bin authelia && chmod +x /usr/local/bin/authelia && rm -f /tmp/authelia.tar.gz; fi && "
        "/usr/local/bin/authelia --version",
    )
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["Internal-App"], "apk add --no-cache python3 curl >/dev/null")
    dexec(cids["Corp-Client"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    dexec(cids["WAN-Untrusted"], "apk add --no-cache curl netcat-openbsd >/dev/null")
    print(f"[setup] Authelia v{AUTHELIA_VER}, NGINX, OpenSSL, Python3, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab: remove OOB switch & NAT
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure 4 routed zones
    dexec(cids["Corp-Client"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.79.10.10/24 dev eth0; ip route replace default via 10.79.10.1")
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.79.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.79.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.79.20.1/24 dev eth2; "
        "ip addr flush dev eth3; ip link set eth3 up; ip addr add 10.79.30.1/24 dev eth3",
    )
    dexec(cids["Auth-Edge-Gateway"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.79.10/24 dev eth0; ip route replace default via 172.16.79.1")
    dexec(cids["Internal-App"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.79.20.10/24 dev eth0; ip route replace default via 10.79.20.1")
    dexec(cids["WAN-Untrusted"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.79.30.10/24 dev eth0; ip route replace default via 10.79.30.1")

    # Local DNS /etc/hosts entries on clients for *.lab.internal -> 172.16.79.10
    hosts_line = "172.16.79.10 auth.lab.internal app.lab.internal admin.lab.internal"
    for target in ("Corp-Client", "WAN-Untrusted", "Auth-Edge-Gateway"):
        dexec(cids[target], f"grep -q 'auth.lab.internal' /etc/hosts || echo '{hosts_line}' >> /etc/hosts")

    # Apply Edge-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "edge-firewall.sh"), f"{cids['Edge-FRR-FW']}:/etc/edge-firewall.sh"], check=True)
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # Mint ephemeral TLS SAN cert for auth/app/admin.lab.internal & copy CA to clients
    dexec(
        cids["Auth-Edge-Gateway"],
        "mkdir -p /etc/nginx/certs /etc/authelia /var/lib/authelia /var/log/nginx /run/nginx && cd /etc/nginx/certs && "
        "openssl req -x509 -newkey rsa:2048 -nodes -keyout edge.key -out edge.crt -days 30 "
        "-subj '/CN=auth.lab.internal' -addext 'subjectAltName=DNS:auth.lab.internal,DNS:app.lab.internal,DNS:admin.lab.internal,IP:172.16.79.10' 2>/dev/null && "
        "chmod 600 edge.key",
    )
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["docker", "cp", f"{cids['Auth-Edge-Gateway']}:/etc/nginx/certs/edge.crt", f"{td}/edge.crt"], check=True)
        for target in ("Corp-Client", "WAN-Untrusted"):
            subprocess.run(["docker", "cp", f"{td}/edge.crt", f"{cids[target]}:/etc/lab-edge-ca.crt"], check=True)

    # Generate real Authelia Argon2id password hashes for netadmin (netsec-admins) & alice (corp-users)
    _, admin_hash_out = dexec(cids["Auth-Edge-Gateway"], "/usr/local/bin/authelia crypto hash generate argon2 --password 'Lab79AdminPass!' | awk '/Digest:/ {print $2}'")
    _, alice_hash_out = dexec(cids["Auth-Edge-Gateway"], "/usr/local/bin/authelia crypto hash generate argon2 --password 'Lab79UserPass!' | awk '/Digest:/ {print $2}'")
    users_yaml = (
        "users:\n"
        "  netadmin:\n"
        "    displayname: 'NetSec Admin'\n"
        f"    password: '{admin_hash_out.strip()}'\n"
        "    email: 'netadmin@lab.internal'\n"
        "    groups:\n"
        "      - 'netsec-admins'\n"
        "      - 'corp-users'\n"
        "  alice:\n"
        "    displayname: 'Alice Corp User'\n"
        f"    password: '{alice_hash_out.strip()}'\n"
        "    email: 'alice@lab.internal'\n"
        "    groups:\n"
        "      - 'corp-users'\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False) as tf:
        tf.write(users_yaml)
        tf_path = tf.name
    try:
        subprocess.run(["docker", "cp", tf_path, f"{cids['Auth-Edge-Gateway']}:/etc/authelia/users_database.yml"], check=True)
    finally:
        os.unlink(tf_path)

    # Start Internal-App (:8080)
    dexec(cids["Internal-App"], "killall python3 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "internal_app.py"), f"{cids['Internal-App']}:/usr/local/bin/internal_app.py"], check=True)
    dexec(cids["Internal-App"], "chmod +x /usr/local/bin/internal_app.py && nohup python3 /usr/local/bin/internal_app.py >/var/log/internal-app.log 2>&1 </dev/null &")

    # Deploy Authelia config & start Authelia (127.0.0.1:9091)
    dexec(cids["Auth-Edge-Gateway"], "killall authelia 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "configuration.yml"), f"{cids['Auth-Edge-Gateway']}:/etc/authelia/configuration.yml"], check=True)
    dexec(cids["Auth-Edge-Gateway"], "rm -f /var/lib/authelia/db.sqlite3 && nohup /usr/local/bin/authelia --config /etc/authelia/configuration.yml >/var/log/authelia.log 2>&1 </dev/null &")

    for _ in range(30):
        rc, out = dexec(cids["Auth-Edge-Gateway"], "curl -sf http://127.0.0.1:9091/api/health", check=False)
        if rc == 0 and "OK" in out:
            break
        time.sleep(0.5)
    else:
        _, logs = dexec(cids["Auth-Edge-Gateway"], "cat /var/log/authelia.log 2>/dev/null || true", check=False)
        raise RuntimeError(f"Authelia failed to start:\n{logs}")

    # Deploy NGINX forward-auth edge config & start NGINX (:443)
    dexec(cids["Auth-Edge-Gateway"], "killall nginx 2>/dev/null || true", check=False)
    subprocess.run(["docker", "cp", str(CFG_DIR / "nginx-edge.conf"), f"{cids['Auth-Edge-Gateway']}:/etc/nginx/nginx.conf"], check=True)
    dexec(cids["Auth-Edge-Gateway"], "nginx -t && nginx")
    print(f"[setup] Authelia v{AUTHELIA_VER} + NGINX HTTPS Forward-Auth + Internal-App + Edge-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
