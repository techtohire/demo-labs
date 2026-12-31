#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-testssl-dmz-tls-cipher-hardening-audit"
BASE_DIR = Path(__file__).resolve().parent.parent

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, headers={"Content-Type": "application/json"} if data else {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True, check=True).stdout

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(4)
    nodes = api("GET", f"/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id") if n.get("properties", {}).get("container_id")}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    # Install tcpdump on Edge-FRR-FW and openssl+procps+coreutils on SecOps-TLS-Auditor via OOB NAT, then disable OOB
    dexec(cids["Edge-FRR-FW"], "if ! which tcpdump >/dev/null 2>&1; then ip route del default 2>/dev/null || true; ip link set eth3 up && udhcpc -i eth3 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth3; ip link set eth3 down")
    dexec(cids["SecOps-TLS-Auditor"], "if ! which openssl >/dev/null 2>&1; then ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q >/dev/null 2>&1 && apk add --no-cache openssl procps coreutils bind-tools >/dev/null 2>&1; fi; ip addr flush dev eth1; ip link set eth1 down")
    for nname in ["DMZ-Web-Gateway", "WAN-Client"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    # Download testssl.sh v3.2.5 and generate lab TLS cert on host
    url = "https://github.com/testssl/testssl.sh/archive/refs/tags/v3.2.5.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        zbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(zbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        tdir = Path(td) / "testssl.sh-3.2.5"
        dexec(cids["SecOps-TLS-Auditor"], "rm -rf /opt/testssl && mkdir -p /opt")
        dcp(tdir, cids["SecOps-TLS-Auditor"], "/opt/testssl")

        cdir = Path(td) / "certs"
        cdir.mkdir()
        ext = cdir / "ext.cnf"
        ext.write_text("subjectAltName=IP:172.16.129.20,DNS:dmz-web-gw.corp\n")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365",
                        "-subj", "/CN=dmz-web-gw.corp", "-addext", "subjectAltName=IP:172.16.129.20",
                        "-keyout", str(cdir/"server.key"), "-out", str(cdir/"server.crt")], check=True, capture_output=True)
        dexec(cids["DMZ-Web-Gateway"], "mkdir -p /etc/tls-gw")
        dcp(cdir / "server.crt", cids["DMZ-Web-Gateway"], "/etc/tls-gw/server.crt")
        dcp(cdir / "server.key", cids["DMZ-Web-Gateway"], "/etc/tls-gw/server.key")

    dexec(cids["Edge-FRR-FW"], """
ip addr flush dev eth0; ip addr add 10.129.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.129.1/24 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
""")
    dexec(cids["SecOps-TLS-Auditor"], "ip addr flush dev eth0; ip addr add 10.129.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.129.10.1")
    dexec(cids["DMZ-Web-Gateway"], "ip addr flush dev eth0; ip addr add 172.16.129.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.129.1")
    dexec(cids["WAN-Client"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(BASE_DIR / "configs/edge-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-iptables.sh && /usr/local/bin/edge-iptables.sh")

    dcp(BASE_DIR / "configs/dmz-tls-server.py", cids["DMZ-Web-Gateway"], "/usr/local/bin/dmz-tls-server.py")
    subprocess.run(["docker", "exec", cids["DMZ-Web-Gateway"], "sh", "-c", "pkill -f '[d]mz-tls-server.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["DMZ-Web-Gateway"], "sh", "-c", "python3 /usr/local/bin/dmz-tls-server.py >/tmp/tls.log 2>&1"], check=True)
    time.sleep(2)

    print("[setup] testssl.sh v3.2.5 Auditor & DMZ TLS Gateway live on 172.16.129.20:8443!")

if __name__ == "__main__":
    main()
