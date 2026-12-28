#!/usr/bin/env python3
"""Provision GNS3 nodes with go-gost v3.3.3, private X.509 mTLS PKI, Untrusted-WAN isolation, and Private-App."""
import json
import os
import pathlib
import subprocess
import tempfile
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-gost-encrypted-mtls-zero-trust-tunnel"
GOST_VERSION = os.environ.get("GOST_VERSION", "3.3.3")
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = BASE_DIR / "configs"


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_containers():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found; run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    return pid, {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed on {cid[:12]}:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.stdout.strip()


def dcp(local_path, cid, remote_path):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure 3-zone routing across Untrusted-WAN
    dexec(
        cids["Untrusted-WAN"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.33.30.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.33.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.33.20.1/24 dev eth2; "
        "iptables-nft -F FORWARD; iptables-nft -P FORWARD ACCEPT; "
        "iptables-nft -A FORWARD -s 10.33.30.0/24 -d 10.33.20.0/24 -p tcp -j DROP",
    )
    dexec(
        cids["Branch-Client"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.33.30.10/24 dev eth0; "
        "ip route replace 172.16.33.0/24 via 10.33.30.1; "
        "ip route replace 10.33.20.0/24 via 10.33.30.1; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["HQ-GOST-GW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.33.10/24 dev eth0; "
        "ip route replace default via 172.16.33.1",
    )
    dexec(
        cids["Private-App"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.33.20.10/24 dev eth0; "
        "ip route replace default via 10.33.20.1",
    )
    print("[1/5] Configured 3-zone routing & blocked direct Branch -> Private-App plaintext bypass")

    # 2. Download official go-gost v3.3.3 static Linux binary onto Branch-Client via OOB-NAT & distribute to HQ-GOST-GW
    cli_cid = cids["Branch-Client"]
    gw_cid = cids["HQ-GOST-GW"]
    has_gost = dexec(cli_cid, "test -x /usr/local/bin/gost && echo yes || echo no")
    if has_gost != "yes":
        print(f"[2/5] Installing curl/openssl & downloading gost v{GOST_VERSION} via OOB-NAT...")
        dexec(
            cli_cid,
            f"apk add --no-cache curl openssl ca-certificates >/dev/null && "
            f"mkdir -p /tmp/gdl /etc/gost-tls && "
            f"curl -fsSL https://github.com/go-gost/gost/releases/download/v{GOST_VERSION}/gost_{GOST_VERSION}_linux_amd64.tar.gz "
            f"| tar -xz -C /tmp/gdl && "
            f"mv /tmp/gdl/gost /usr/local/bin/gost && chmod +x /usr/local/bin/gost && rm -rf /tmp/gdl",
        )
    else:
        dexec(cli_cid, "mkdir -p /etc/gost-tls")

    # Shut down temporary OOB-NAT immediately so tunnel runs 100% air-gapped!
    dexec(cli_cid, "ip link set eth1 down")

    # 3. Generate private Root CA, HQ server cert (SAN: hq-gw.corp.example + IP:172.16.33.10), valid Branch client cert, and rogue cert
    dexec(
        cli_cid,
        "cd /etc/gost-tls && "
        "openssl genrsa -out ca.key 2048 2>/dev/null && "
        "openssl req -x509 -new -nodes -key ca.key -sha256 -days 30 -subj '/CN=Corp-GOST-Root-CA' -out ca.crt 2>/dev/null && "
        "cat > srv.ext <<'EXT'\nsubjectAltName=DNS:hq-gw.corp.example,IP:172.16.33.10\nextendedKeyUsage=serverAuth\nEXT\n"
        "openssl genrsa -out server.key 2048 2>/dev/null && "
        "openssl req -new -key server.key -subj '/CN=hq-gw.corp.example' -out server.csr 2>/dev/null && "
        "openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 7 -sha256 -extfile srv.ext 2>/dev/null && "
        "cat > cli.ext <<'EXT'\nextendedKeyUsage=clientAuth\nEXT\n"
        "openssl genrsa -out client.key 2048 2>/dev/null && "
        "openssl req -new -key client.key -subj '/CN=branch-client.corp.example' -out client.csr 2>/dev/null && "
        "openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out client.crt -days 7 -sha256 -extfile cli.ext 2>/dev/null && "
        "openssl genrsa -out rogue.key 2048 2>/dev/null && "
        "openssl req -x509 -new -nodes -key rogue.key -sha256 -days 7 -subj '/CN=rogue.evil.example' -out rogue.crt 2>/dev/null",
    )

    # Distribute gost binary & server certs cleanly to HQ-GOST-GW via temporary local dir
    with tempfile.TemporaryDirectory() as td:
        td_path = pathlib.Path(td)
        for remote, local in (
            ("/usr/local/bin/gost", td_path / "gost"),
            ("/etc/gost-tls/ca.crt", td_path / "ca.crt"),
            ("/etc/gost-tls/server.crt", td_path / "server.crt"),
            ("/etc/gost-tls/server.key", td_path / "server.key"),
        ):
            subprocess.run(["docker", "cp", f"{cli_cid}:{remote}", str(local)], check=True)
        dexec(gw_cid, "mkdir -p /etc/gost-tls")
        dcp(td_path / "gost", gw_cid, "/usr/local/bin/gost")
        dcp(td_path / "ca.crt", gw_cid, "/etc/gost-tls/ca.crt")
        dcp(td_path / "server.crt", gw_cid, "/etc/gost-tls/server.crt")
        dcp(td_path / "server.key", gw_cid, "/etc/gost-tls/server.key")
        dexec(gw_cid, "chmod +x /usr/local/bin/gost")

    ver_cli = dexec(cli_cid, "/usr/local/bin/gost -V")
    ver_gw = dexec(gw_cid, "/usr/local/bin/gost -V")
    print(f"[2/5] gost ready & mTLS certs distributed: Client={ver_cli} | GW={ver_gw} | OOB-eth1=down")

    # 4. Deploy Private-App (:9000) & start HQ-GOST-GW mTLS server (:8443) + Branch-Client mTLS tunnel (:8080)
    app_cid = cids["Private-App"]
    dcp(CFG_DIR / "private_app.py", app_cid, "/usr/local/bin/private_app.py")
    dexec(app_cid, "(killall python3 2>/dev/null || true); rm -f /tmp/private_app.jsonl")
    dstart(app_cid, "python3 /usr/local/bin/private_app.py >/tmp/app.log 2>&1")

    dcp(CFG_DIR / "gost-server.yml", gw_cid, "/etc/gost-tls/gost-server.yml")
    dexec(gw_cid, "killall gost 2>/dev/null || true")
    dstart(gw_cid, "/usr/local/bin/gost -C /etc/gost-tls/gost-server.yml >/tmp/gost-server.log 2>&1")

    dcp(CFG_DIR / "gost-client.yml", cli_cid, "/etc/gost-tls/gost-client.yml")
    dexec(cli_cid, "killall gost 2>/dev/null || true")
    dstart(cli_cid, "/usr/local/bin/gost -C /etc/gost-tls/gost-client.yml >/tmp/gost-client.log 2>&1")
    time.sleep(2.0)
    print("[3/5] Started Private-App (:9000), HQ-GOST-GW mTLS relay (:8443) & Branch-Client tunnel (127.0.0.1:8080)")

    # 5. Quick smoke test
    smoke = dexec(cli_cid, "curl -fsS --max-time 4 http://127.0.0.1:8080/health")
    print(f"[4/5] Smoke test over encrypted mTLS tunnel: {smoke}")
    print("[5/5] Setup complete — ready for scripts/verify.py")


if __name__ == "__main__":
    main()
