#!/usr/bin/env python3
"""Provision GNS3 nodes with TruffleHog v3.101.0, DevOps-Git-Srv HTTP bare repo, Edge-FRR-FW & Prod-Vault."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-trufflehog-internal-git-secret-audit"
TH_VERSION = os.environ.get("TRUFFLEHOG_VERSION", "3.101.0")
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

    # 1. Configure 3-zone routing + Edge-FRR-FW isolation blocking Sec-Scanner -> Prod-Vault
    dexec(
        cids["Edge-FRR-FW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.35.30.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.35.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.35.20.1/24 dev eth2; "
        "iptables-nft -F FORWARD; iptables-nft -P FORWARD ACCEPT; "
        "iptables-nft -A FORWARD -s 10.35.30.0/24 -d 10.35.20.0/24 -p tcp -j DROP",
    )
    dexec(
        cids["Sec-Scanner"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.35.30.10/24 dev eth0; "
        "ip route replace 172.16.35.0/24 via 10.35.30.1; "
        "ip route replace 10.35.20.0/24 via 10.35.30.1; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["DevOps-Git-Srv"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.35.10/24 dev eth0; "
        "ip route replace default via 172.16.35.1",
    )
    dexec(
        cids["Prod-Vault"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.35.20.10/24 dev eth0; "
        "ip route replace default via 10.35.20.1",
    )
    print("[1/5] Configured 3-zone routing & blocked Sec-Scanner -> Prod-Vault (:9000) direct access")

    # 2. Install git/curl/openssl & download TruffleHog v3.101.0 via OOB-NAT on Sec-Scanner
    scan_cid = cids["Sec-Scanner"]
    has_th = dexec(scan_cid, "test -x /usr/local/bin/trufflehog && echo yes || echo no")
    if has_th != "yes":
        print(f"[2/5] Installing git/curl/openssl & downloading TruffleHog v{TH_VERSION} via OOB-NAT...")
        dexec(
            scan_cid,
            f"apk add --no-cache curl git openssl ca-certificates >/dev/null && "
            f"mkdir -p /tmp/thdl && "
            f"curl -fsSL https://github.com/trufflesecurity/trufflehog/releases/download/v{TH_VERSION}/trufflehog_{TH_VERSION}_linux_amd64.tar.gz "
            f"| tar -xz -C /tmp/thdl && "
            f"mv /tmp/thdl/trufflehog /usr/local/bin/trufflehog && chmod +x /usr/local/bin/trufflehog && rm -rf /tmp/thdl",
        )

    # Also build the exposed/clean bare Git repos on Sec-Scanner (which has git+openssl) and sync to DevOps-Git-Srv!
    # Wait: even cleaner, copy git & init_git_repo.sh -> build Phase 1 & Phase 2 bare repos cleanly right onto DevOps-Git-Srv!
    dcp(CFG_DIR / "init_git_repo.sh", scan_cid, "/usr/local/bin/init_git_repo.sh")
    dexec(scan_cid, "chmod +x /usr/local/bin/init_git_repo.sh && mkdir -p /srv/git-bundles")
    dexec(
        scan_cid,
        "sh /usr/local/bin/init_git_repo.sh exposed >/dev/null && "
        "tar -czf /srv/git-bundles/exposed.tar.gz -C /srv/git corp-netops.git && "
        "sh /usr/local/bin/init_git_repo.sh clean >/dev/null && "
        "tar -czf /srv/git-bundles/clean.tar.gz -C /srv/git corp-netops.git && "
        "rm -rf /srv/git",
    )

    # Shut down temporary OOB-NAT immediately so secret scanning runs 100% air-gapped!
    dexec(scan_cid, "ip link set eth1 down")

    # Transfer exposed & clean bare Git archives to DevOps-Git-Srv
    git_cid = cids["DevOps-Git-Srv"]
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td_path = pathlib.Path(td)
        for name in ("exposed.tar.gz", "clean.tar.gz"):
            subprocess.run(["docker", "cp", f"{scan_cid}:/srv/git-bundles/{name}", str(td_path / name)], check=True)
        dexec(git_cid, "mkdir -p /srv/git /srv/git-bundles")
        for name in ("exposed.tar.gz", "clean.tar.gz"):
            dcp(td_path / name, git_cid, f"/srv/git-bundles/{name}")

    # Extract Phase 1 exposed repo & serve /srv/git via HTTP :8000
    dexec(git_cid, "rm -rf /srv/git/corp-netops.git && tar -xzf /srv/git-bundles/exposed.tar.gz -C /srv/git && (killall python3 2>/dev/null || true)")
    dstart(git_cid, "python3 -m http.server 8000 --directory /srv/git >/tmp/git_http.log 2>&1")

    # Start Prod-Vault mock listener on :9000
    vault_cid = cids["Prod-Vault"]
    dexec(vault_cid, "killall python3 2>/dev/null || true")
    dstart(
        vault_cid,
        "python3 -c 'import http.server; "
        "H=type(\"H\",(http.server.BaseHTTPRequestHandler,),{\"log_message\":lambda *a:None,"
        "\"do_GET\":lambda s:(s.send_response(200),s.end_headers(),s.wfile.write(b\"VAULT_INTERNAL_ONLY\\n\"))}); "
        "http.server.ThreadingHTTPServer((\"0.0.0.0\",9000),H).serve_forever()'",
    )
    time.sleep(1.5)
    ver = dexec(scan_cid, "/usr/local/bin/trufflehog --version 2>&1 | head -n 1")
    print(f"[2/5] TruffleHog ready: {ver} | OOB-eth1=down")
    print("[3/5] DevOps-Git-Srv (:8000) serving Phase 1 bare Git repo (exposed history)")
    print("[4/5] Prod-Vault (:9000) isolated behind Edge-FRR-FW")
    info = dexec(scan_cid, "curl -fsS http://172.16.35.10:8000/corp-netops.git/info/refs | head -n 1")
    print(f"[5/5] Routed Git HTTP reachability verified: {info}")


if __name__ == "__main__":
    main()
