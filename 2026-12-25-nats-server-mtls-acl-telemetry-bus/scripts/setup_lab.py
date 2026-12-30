#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-nats-server-mtls-acl-telemetry-bus"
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

    dexec(cids["Edge-FRR-FW"], "if ! which tcpdump >/dev/null 2>&1; then ip route del default 2>/dev/null || true; ip link set eth4 up && udhcpc -i eth4 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth4; ip link set eth4 down")
    for nname in ["Edge-Telemetry-Sensor", "NATS-Broker", "SOC-Consumer", "WAN-Attacker"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    # Download nats-server v2.15.4 static binary & generate lab TLS certs on host
    url = "https://github.com/nats-io/nats-server/releases/download/v2.15.4/nats-server-v2.15.4-linux-amd64.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        zbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(zbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        binp = next(Path(td).rglob("nats-server"))
        os.chmod(binp, 0o755)
        dcp(binp, cids["NATS-Broker"], "/usr/local/bin/nats-server")

        # Generate self-signed CA + server cert with IP SAN 172.16.127.10
        cdir = Path(td) / "certs"
        cdir.mkdir()
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365",
                        "-subj", "/CN=Lab-NATS-CA", "-keyout", str(cdir/"ca.key"), "-out", str(cdir/"ca.crt")], check=True, capture_output=True)
        ext = cdir / "ext.cnf"
        ext.write_text("subjectAltName=IP:172.16.127.10,DNS:dmz-nats-telemetry-broker\n")
        subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=172.16.127.10", "-keyout", str(cdir/"server.key"), "-out", str(cdir/"server.csr")], check=True, capture_output=True)
        subprocess.run(["openssl", "x509", "-req", "-in", str(cdir/"server.csr"), "-CA", str(cdir/"ca.crt"), "-CAkey", str(cdir/"ca.key"),
                        "-CAcreateserial", "-out", str(cdir/"server.crt"), "-days", "365", "-extfile", str(ext)], check=True, capture_output=True)

        for nname in ["NATS-Broker", "Edge-Telemetry-Sensor", "SOC-Consumer"]:
            dexec(cids[nname], "mkdir -p /etc/nats/certs")
            dcp(cdir / "ca.crt", cids[nname], "/etc/nats/certs/ca.crt")
        dcp(cdir / "server.crt", cids["NATS-Broker"], "/etc/nats/certs/server.crt")
        dcp(cdir / "server.key", cids["NATS-Broker"], "/etc/nats/certs/server.key")

    # Configure IP addressing & routing
    dexec(cids["Edge-FRR-FW"], """
ip addr flush dev eth0; ip addr add 10.127.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.127.1/24 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 172.16.128.1/24 dev eth2; ip link set eth2 up
ip addr flush dev eth3; ip addr add 198.51.100.1/24 dev eth3; ip link set eth3 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
""")
    dexec(cids["Edge-Telemetry-Sensor"], "ip addr flush dev eth0; ip addr add 10.127.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.127.10.1")
    dexec(cids["NATS-Broker"], "ip addr flush dev eth0; ip addr add 172.16.127.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.127.1")
    dexec(cids["SOC-Consumer"], "ip addr flush dev eth0; ip addr add 172.16.128.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.128.1")
    dexec(cids["WAN-Attacker"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(BASE_DIR / "configs/edge-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-iptables.sh && /usr/local/bin/edge-iptables.sh")

    for nname in ["Edge-Telemetry-Sensor", "SOC-Consumer"]:
        dcp(BASE_DIR / "configs/nats-tls-client.py", cids[nname], "/usr/local/bin/nats-tls-client.py")

    dcp(BASE_DIR / "configs/nats-server.conf", cids["NATS-Broker"], "/etc/nats/nats-server.conf")
    subprocess.run(["docker", "exec", cids["NATS-Broker"], "sh", "-c", "pkill -f '[n]ats-server' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["NATS-Broker"], "sh", "-c", "/usr/local/bin/nats-server -c /etc/nats/nats-server.conf >/tmp/nats.log 2>&1"], check=True)
    time.sleep(2)

    ver = dexec(cids["NATS-Broker"], "/usr/local/bin/nats-server -v").strip()
    print(f"[setup] TLS 1.3 NATS Telemetry Broker live on 172.16.127.10:4222! ({ver})")

if __name__ == "__main__":
    main()
