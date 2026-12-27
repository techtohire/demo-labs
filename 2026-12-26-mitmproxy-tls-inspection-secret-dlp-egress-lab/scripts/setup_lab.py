#!/usr/bin/env python3
"""Configure IPs, hairpin iptables-nft firewall, dual-leg TLS CAs, mitmdump v12.3.2 DLP gateway, and External SaaS API."""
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
    "GNS3_PROJECT", "ag-demo-mitmproxy-tls-inspection-secret-dlp-egress-lab"
)
DLP_API_KEY = os.environ.get("DLP_API_KEY", "mitm-dlp-policy-2026")
MITMPROXY_BIN_DIR = pathlib.Path(os.environ.get("MITMPROXY_BIN_DIR", "/usr/local/bin"))

DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS_DIR = DEMO_ROOT / "configs"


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


def dcp(src: pathlib.Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def wait_port(cid: str, host: str, port: int, timeout: float = 20.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True)
        if r.returncode == 0:
            return
        time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for {host}:{port} on {cid}")


def generate_saas_pki(tmpdir: pathlib.Path):
    """Generate a lab SaaS Root CA and leaf certificate for saas.external.lab using openssl."""
    ca_key = tmpdir / "saas-ca.key"
    ca_pem = tmpdir / "saas-ca.pem"
    srv_key = tmpdir / "saas-server.key"
    srv_csr = tmpdir / "saas-server.csr"
    srv_pem = tmpdir / "saas-server.pem"
    ext_cfg = tmpdir / "ext.cnf"
    ext_cfg.write_text(
        "basicConstraints=CA:FALSE\n"
        "keyUsage=digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectAltName=DNS:saas.external.lab,IP:10.167.30.10\n"
    )
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(ca_key), "-out", str(ca_pem), "-days", "365",
            "-subj", "/CN=External-SaaS-Lab-Root-CA/O=SaaS-PKI",
        ],
        check=True, capture_output=True,
    )
    subprocess.run(
        [
            "openssl", "req", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(srv_key), "-out", str(srv_csr),
            "-subj", "/CN=saas.external.lab/O=External-SaaS",
        ],
        check=True, capture_output=True,
    )
    subprocess.run(
        [
            "openssl", "x509", "-req", "-in", str(srv_csr),
            "-CA", str(ca_pem), "-CAkey", str(ca_key), "-CAcreateserial",
            "-out", str(srv_pem), "-days", "365", "-extfile", str(ext_cfg),
        ],
        check=True, capture_output=True,
    )
    return ca_pem, srv_pem, srv_key


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}

    mitmdump_bin = MITMPROXY_BIN_DIR / "mitmdump"
    if not mitmdump_bin.exists():
        sys.exit(
            f"ERROR: mitmdump binary not found in {MITMPROXY_BIN_DIR}. "
            "Set MITMPROXY_BIN_DIR to the directory containing mitmdump v12.3.2."
        )

    # 1. Configure IP addressing, /etc/hosts, and mandatory hairpin iptables-nft rules
    ip_plan = {
        "Edge-Firewall": [
            "ip addr flush dev eth0; ip addr add 10.167.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.167.20.1/24 dev eth1; ip link set eth1 up",
            "ip addr flush dev eth2; ip addr add 10.167.30.1/24 dev eth2; ip link set eth2 up",
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
            "iptables-nft -F FORWARD",
            "iptables-nft -P FORWARD ACCEPT",
            # Mandatory Hairpin Enforcement: block direct Corp-Workstation -> External-SaaS bypass
            "iptables-nft -I FORWARD 1 -s 10.167.10.0/24 -d 10.167.30.0/24 -j DROP",
        ],
        "Corp-Workstation": [
            "ip addr flush dev eth0; ip addr add 10.167.10.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.167.10.1",
            "grep -q 'saas.external.lab' /etc/hosts || echo '10.167.30.10 saas.external.lab' >> /etc/hosts",
        ],
        "Mitmproxy-TLS-Gateway": [
            "ip addr flush dev eth0; ip addr add 10.167.20.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.167.20.1",
            "grep -q 'saas.external.lab' /etc/hosts || echo '10.167.30.10 saas.external.lab' >> /etc/hosts",
            "mkdir -p /etc/mitmproxy /var/log",
        ],
        "External-SaaS-API": [
            "ip addr flush dev eth0; ip addr add 10.167.30.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.167.30.1",
            "mkdir -p /etc/saas /var/log",
        ],
    }
    for name, cmds in ip_plan.items():
        dexec(nodes[name], " && ".join(cmds))
    print("1. Configured IPv4 routing and Edge-Firewall mandatory hairpin enforcement.")

    # 2. Generate SaaS CA + server cert and deploy to External-SaaS-API, Mitmproxy-TLS-Gateway & Corp-Workstation
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        ca_pem, srv_pem, srv_key = generate_saas_pki(tdp)
        dcp(srv_pem, nodes["External-SaaS-API"], "/etc/saas/saas-server.pem")
        dcp(srv_key, nodes["External-SaaS-API"], "/etc/saas/saas-server.key")
        dcp(ca_pem, nodes["Mitmproxy-TLS-Gateway"], "/etc/mitmproxy/saas-ca.pem")
        dcp(ca_pem, nodes["Corp-Workstation"], "/etc/saas-ca.pem")

        # 3. Deploy binaries and scripts
        dcp(mitmdump_bin, nodes["Mitmproxy-TLS-Gateway"], "/usr/local/bin/mitmdump")
        dexec(nodes["Mitmproxy-TLS-Gateway"], "chmod +x /usr/local/bin/mitmdump")
        dcp(CONFIGS_DIR / "dlp_guard.py", nodes["Mitmproxy-TLS-Gateway"], "/etc/mitmproxy/dlp_guard.py")
        dcp(CONFIGS_DIR / "external-saas-https.py", nodes["External-SaaS-API"], "/usr/local/bin/external-saas-https.py")
        print("2. Deployed mitmdump v12.3.2, DLP addon (with embedded Policy API :9090), and TLS 1.3 SaaS server.")

        # 4. Stop old processes cleanly
        dexec(nodes["External-SaaS-API"], "pkill -9 -f '[e]xternal-saas-https.py' || true", check=False)
        dexec(nodes["Mitmproxy-TLS-Gateway"], "pkill -9 -f '[m]itmdump' || true", check=False)

        # 5. Start services
        dexec(nodes["External-SaaS-API"], "rm -f /var/log/saas-received.jsonl")
        dexec(
            nodes["External-SaaS-API"],
            "nohup python3 /usr/local/bin/external-saas-https.py >/var/log/saas.log 2>&1 &",
        )
        dexec(nodes["Mitmproxy-TLS-Gateway"], "rm -f /var/log/mitmproxy-dlp.jsonl")
        dexec(
            nodes["Mitmproxy-TLS-Gateway"],
            f"DLP_API_KEY='{DLP_API_KEY}' nohup /usr/local/bin/mitmdump --listen-host 0.0.0.0 --listen-port 8080 "
            "--set confdir=/etc/mitmproxy/certs "
            "--set ssl_verify_upstream_trusted_ca=/etc/mitmproxy/saas-ca.pem "
            "-s /etc/mitmproxy/dlp_guard.py >/var/log/mitmdump.log 2>&1 &",
        )

        wait_port(nodes["External-SaaS-API"], "127.0.0.1", 443)
        wait_port(nodes["Edge-Firewall"], "10.167.20.10", 9090)
        wait_port(nodes["Edge-Firewall"], "10.167.20.10", 8080)

        # Wait for mitmproxy Enterprise CA certificate generation and distribute to Corp-Workstation
        mitm_ca_local = tdp / "mitmproxy-ca-cert.pem"
        deadline = time.time() + 15.0
        while time.time() < deadline:
            r = subprocess.run(
                ["docker", "cp", f"{nodes['Mitmproxy-TLS-Gateway']}:/etc/mitmproxy/certs/mitmproxy-ca-cert.pem", str(mitm_ca_local)],
                capture_output=True,
            )
            if r.returncode == 0 and mitm_ca_local.exists() and mitm_ca_local.stat().st_size > 200:
                break
            time.sleep(0.5)
        if not mitm_ca_local.exists():
            mlog = dexec(nodes["Mitmproxy-TLS-Gateway"], "cat /var/log/mitmdump.log 2>/dev/null || true", check=False)
            sys.exit(f"ERROR: mitmproxy-ca-cert.pem was not generated.\nLOG:\n{mlog}")

        dcp(mitm_ca_local, nodes["Corp-Workstation"], "/etc/mitmproxy-ca-cert.pem")
    print("3. Exported Mitmproxy Enterprise Root CA to Corp-Workstation and verified all services listening.")


if __name__ == "__main__":
    main()
