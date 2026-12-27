#!/usr/bin/env python3
"""Provision Edge-FRR-FW hairpin policy, Lab mTLS PKI, Legacy-Plaintext-API, and Ghostunnel v1.12.0."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ghostunnel-mtls-zero-trust-legacy-service-proxy")
GHOSTUNNEL_BIN = os.environ.get("GHOSTUNNEL_BIN", "/tmp/ag_probe/ghostunnel/ghostunnel-linux-amd64")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "configs")


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"docker exec {cid} failed ({p.returncode}): {cmd}\n{p.stdout}\n{p.stderr}")
    return (p.stdout + p.stderr).strip()


def dcp(src: str, cid: str, dst: str):
    subprocess.run(["docker", "cp", src, f"{cid}:{dst}"], check=True)


def mint_mtls_pki(tmpd: str) -> dict:
    """Mint private Root CA + Server cert (SAN=IP:10.153.30.10,DNS:treasury.corp.lab) + 2 client certs."""
    paths = {}
    ca_key, ca_crt = os.path.join(tmpd, "ca.key"), os.path.join(tmpd, "ca.crt")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", ca_key, "-out", ca_crt, "-days", "30", "-subj", "/CN=Lab-ZeroTrust-Root-CA"], check=True, capture_output=True)
    paths["ca_crt"] = ca_crt

    # Server cert
    s_key, s_csr, s_crt = os.path.join(tmpd, "server.key"), os.path.join(tmpd, "server.csr"), os.path.join(tmpd, "server.crt")
    s_ext = os.path.join(tmpd, "srv.ext")
    open(s_ext, "w").write("subjectAltName=DNS:treasury.corp.lab,IP:10.153.30.10\nextendedKeyUsage=serverAuth\n")
    subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", s_key, "-out", s_csr, "-subj", "/CN=treasury.corp.lab"], check=True, capture_output=True)
    subprocess.run(["openssl", "x509", "-req", "-in", s_csr, "-CA", ca_crt, "-CAkey", ca_key, "-CAcreateserial", "-out", s_crt, "-days", "30", "-extfile", s_ext], check=True, capture_output=True)
    paths["server_crt"], paths["server_key"] = s_crt, s_key

    # Client certs (authorized vs rogue)
    c_ext = os.path.join(tmpd, "cli.ext")
    open(c_ext, "w").write("extendedKeyUsage=clientAuth\n")
    for tag, cn in [("auth", "payments-svc.corp.lab"), ("rogue", "rogue-intern.corp.lab")]:
        k, csr, crt = os.path.join(tmpd, f"{tag}.key"), os.path.join(tmpd, f"{tag}.csr"), os.path.join(tmpd, f"{tag}.crt")
        subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", k, "-out", csr, "-subj", f"/CN={cn}"], check=True, capture_output=True)
        subprocess.run(["openssl", "x509", "-req", "-in", csr, "-CA", ca_crt, "-CAkey", ca_key, "-CAcreateserial", "-out", crt, "-days", "30", "-extfile", c_ext], check=True, capture_output=True)
        paths[f"{tag}_crt"], paths[f"{tag}_key"] = crt, k
    return paths


def main():
    if not os.path.exists(GHOSTUNNEL_BIN):
        sys.exit(f"ERROR: ghostunnel binary not found at {GHOSTUNNEL_BIN}. Set GHOSTUNNEL_BIN.")

    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}

    for name, cmd in {
        "Authorized-Client": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.153.10.10/24 dev eth0; ip route replace default via 10.153.10.1; grep -q treasury.corp.lab /etc/hosts || echo '10.153.30.10 treasury.corp.lab' >> /etc/hosts",
        "Ghostunnel-mTLS-Proxy": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.153.30.10/24 dev eth0; ip route replace default via 10.153.30.1",
        "Legacy-Plaintext-API": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.153.20.10/24 dev eth0; ip route replace default via 10.153.20.1",
        "WAN-Attacker": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 198.51.100.20/24 dev eth0; ip route replace default via 198.51.100.1",
        "Edge-FRR-FW": (
            "for i in eth0 eth1 eth2 eth3; do ip addr flush dev $i; ip link set $i up; done; "
            "ip addr add 10.153.10.1/24 dev eth0; ip addr add 10.153.30.1/24 dev eth1; "
            "ip addr add 10.153.20.1/24 dev eth2; ip addr add 198.51.100.1/24 dev eth3"
        ),
    }.items():
        dexec(nodes[name], cmd)
        print(f"Configured {name}")

    dcp(os.path.join(CFG, "edge-frr-fw.sh"), nodes["Edge-FRR-FW"], "/tmp/edge-frr-fw.sh")
    print(dexec(nodes["Edge-FRR-FW"], "chmod +x /tmp/edge-frr-fw.sh && /tmp/edge-frr-fw.sh"))

    # Start Legacy-Plaintext-API (:8080)
    api_cid = nodes["Legacy-Plaintext-API"]
    dexec(api_cid, "killall python3 2>/dev/null || true", check=False)
    dcp(os.path.join(CFG, "legacy-plaintext-api.py"), api_cid, "/usr/local/bin/legacy-plaintext-api.py")
    subprocess.run(["docker", "exec", "-d", api_cid, "sh", "-c", "python3 /usr/local/bin/legacy-plaintext-api.py >/var/log/legacy-api.log 2>&1"], check=True)
    print("Started Legacy-Plaintext-API on 10.153.20.10:8080")

    # Mint PKI & stage onto Ghostunnel-mTLS-Proxy and Authorized-Client
    with tempfile.TemporaryDirectory() as tmpd:
        pki = mint_mtls_pki(tmpd)
        gt = nodes["Ghostunnel-mTLS-Proxy"]
        dexec(gt, "pkill -x ghostunnel 2>/dev/null || true", check=False)
        dexec(gt, "mkdir -p /etc/mtls")
        dcp(GHOSTUNNEL_BIN, gt, "/usr/local/bin/ghostunnel")
        dexec(gt, "chmod +x /usr/local/bin/ghostunnel")
        for src, dst in [(pki["ca_crt"], "/etc/mtls/ca.crt"), (pki["server_crt"], "/etc/mtls/server.crt"), (pki["server_key"], "/etc/mtls/server.key")]:
            dcp(src, gt, dst)

        cli = nodes["Authorized-Client"]
        dexec(cli, "mkdir -p /etc/mtls")
        for src, dst in [
            (pki["ca_crt"], "/etc/mtls/ca.crt"),
            (pki["auth_crt"], "/etc/mtls/auth.crt"),
            (pki["auth_key"], "/etc/mtls/auth.key"),
            (pki["rogue_crt"], "/etc/mtls/rogue.crt"),
            (pki["rogue_key"], "/etc/mtls/rogue.key"),
        ]:
            dcp(src, cli, dst)

    gt = nodes["Ghostunnel-mTLS-Proxy"]
    ver = dexec(gt, "ghostunnel --version")
    print(f"Staged ghostunnel {ver} on Ghostunnel-mTLS-Proxy")
    gt_cmd = (
        "ghostunnel server "
        "--listen 0.0.0.0:8443 "
        "--target 10.153.20.10:8080 --unsafe-target "
        "--cert /etc/mtls/server.crt --key /etc/mtls/server.key "
        "--cacert /etc/mtls/ca.crt "
        "--allow-cn payments-svc.corp.lab "
        "--status http://127.0.0.1:8444 "
        ">/var/log/ghostunnel.log 2>&1"
    )
    subprocess.run(["docker", "exec", "-d", gt, "sh", "-c", gt_cmd], check=True)
    time.sleep(2.0)
    print("Started Ghostunnel mTLS Server on 10.153.30.10:8443 -> 10.153.20.10:8080 (--allow-cn payments-svc.corp.lab)")


if __name__ == "__main__":
    main()
