#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-k6-ebgp-slo-threshold-gate-monitoring"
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

    dexec(cids["R1-Edge"], "if ! which tc >/dev/null 2>&1; then ip route del default 2>/dev/null || true; ip link set eth3 up && udhcpc -i eth3 -n -q >/dev/null 2>&1 && apk add --no-cache iproute2-tc >/dev/null 2>&1; fi; ip addr flush dev eth3; ip link set eth3 down")
    dexec(cids["R2-Core"], "if ! which tcpdump >/dev/null 2>&1; then ip route del default 2>/dev/null || true; ip link set eth2 up && udhcpc -i eth2 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth2; ip link set eth2 down")
    for nname in ["NetOps-K6-Runner", "Prod-API-Service", "WAN-Flood"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    url = "https://github.com/grafana/k6/releases/download/v2.4.0/k6-v2.4.0-linux-amd64.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        zbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(zbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        binp = next(p for p in Path(td).rglob("k6") if p.is_file())
        os.chmod(binp, 0o755)
        dcp(binp, cids["NetOps-K6-Runner"], "/usr/local/bin/k6")

    dexec(cids["R1-Edge"], """
ip addr flush dev eth0; ip addr add 10.133.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 10.133.12.1/30 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
pgrep bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1
""")
    dexec(cids["R2-Core"], """
ip addr flush dev eth0; ip addr add 10.133.12.2/30 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.133.1/24 dev eth1; ip link set eth1 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
pgrep bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1
""")
    time.sleep(2)
    dcp(BASE_DIR / "configs/r1-frr.conf", cids["R1-Edge"], "/tmp/r1-frr.conf")
    dexec(cids["R1-Edge"], "vtysh -f /tmp/r1-frr.conf")
    dcp(BASE_DIR / "configs/r2-frr.conf", cids["R2-Core"], "/tmp/r2-frr.conf")
    dexec(cids["R2-Core"], "vtysh -f /tmp/r2-frr.conf")

    dexec(cids["NetOps-K6-Runner"], "ip addr flush dev eth0; ip addr add 10.133.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.133.10.1")
    dexec(cids["Prod-API-Service"], "ip addr flush dev eth0; ip addr add 172.16.133.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.133.1")
    dexec(cids["WAN-Flood"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(BASE_DIR / "configs/r1-iptables.sh", cids["R1-Edge"], "/usr/local/bin/r1-iptables.sh")
    dexec(cids["R1-Edge"], "chmod +x /usr/local/bin/r1-iptables.sh && /usr/local/bin/r1-iptables.sh")
    dcp(BASE_DIR / "configs/slo-check.js", cids["NetOps-K6-Runner"], "/opt/slo-check.js")

    dcp(BASE_DIR / "configs/prod-api-service.py", cids["Prod-API-Service"], "/usr/local/bin/prod-api-service.py")
    subprocess.run(["docker", "exec", cids["Prod-API-Service"], "sh", "-c", "pkill -f '[p]rod-api-service.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Prod-API-Service"], "sh", "-c", "python3 /usr/local/bin/prod-api-service.py >/tmp/api.log 2>&1"], check=True)

    for _ in range(25):
        rt = dexec(cids["R1-Edge"], "ip route show 172.16.133.0/24")
        if "10.133.12.2" in rt:
            break
        time.sleep(1)
    ver = dexec(cids["NetOps-K6-Runner"], "/usr/local/bin/k6 version").strip()
    print(f"[setup] FRR eBGP converged & Grafana k6 live! ({ver})")

if __name__ == "__main__":
    main()
