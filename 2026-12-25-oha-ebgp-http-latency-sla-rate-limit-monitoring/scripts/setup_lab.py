#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-oha-ebgp-http-latency-sla-rate-limit-monitoring"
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

    # Install iproute2-tc on R1-Edge and tcpdump on R2-Core via OOB NAT, then disable OOB links
    dexec(cids["R1-Edge"], "if ! which tc >/dev/null 2>&1; then ip link set eth3 up && udhcpc -i eth3 -n -q >/dev/null 2>&1 && apk add --no-cache iproute2-tc >/dev/null 2>&1; fi; ip addr flush dev eth3; ip link set eth3 down")
    dexec(cids["R2-Core"], "if ! which tcpdump >/dev/null 2>&1; then ip link set eth2 up && udhcpc -i eth2 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth2; ip link set eth2 down")
    for nname in ["NetOps-Oha-Probe", "Prod-API-Target", "WAN-Attacker"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    # Download hatoo/oha v1.17.0 static binary and copy to NetOps-Oha-Probe
    with tempfile.TemporaryDirectory() as td:
        binp = Path(td) / "oha"
        binp.write_bytes(urllib.request.urlopen("https://github.com/hatoo/oha/releases/download/v1.17.0/oha-linux-amd64", timeout=60).read())
        os.chmod(binp, 0o755)
        dcp(binp, cids["NetOps-Oha-Probe"], "/usr/local/bin/oha")

    # Configure IP addressing & routing
    dexec(cids["R1-Edge"], """
ip addr flush dev eth0; ip addr add 10.121.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 10.121.12.1/30 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
pgrep bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1
""")
    dexec(cids["R2-Core"], """
ip addr flush dev eth0; ip addr add 10.121.12.2/30 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.121.1/24 dev eth1; ip link set eth1 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
pgrep bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1
""")
    time.sleep(2)
    dcp(BASE_DIR / "configs/r1-frr.conf", cids["R1-Edge"], "/tmp/r1-frr.conf")
    dexec(cids["R1-Edge"], "vtysh -f /tmp/r1-frr.conf")
    dcp(BASE_DIR / "configs/r2-frr.conf", cids["R2-Core"], "/tmp/r2-frr.conf")
    dexec(cids["R2-Core"], "vtysh -f /tmp/r2-frr.conf")

    dexec(cids["NetOps-Oha-Probe"], "ip addr flush dev eth0; ip addr add 10.121.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.121.10.1")
    dexec(cids["Prod-API-Target"], "ip addr flush dev eth0; ip addr add 172.16.121.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.121.1")
    dexec(cids["WAN-Attacker"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(BASE_DIR / "configs/r1-iptables.sh", cids["R1-Edge"], "/usr/local/bin/r1-iptables.sh")
    dexec(cids["R1-Edge"], "chmod +x /usr/local/bin/r1-iptables.sh && /usr/local/bin/r1-iptables.sh")

    dcp(BASE_DIR / "configs/prod-api-server.py", cids["Prod-API-Target"], "/usr/local/bin/prod-api-server.py")
    subprocess.run(["docker", "exec", cids["Prod-API-Target"], "sh", "-c", "pkill -f '[p]rod-api-server.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Prod-API-Target"], "sh", "-c", "python3 /usr/local/bin/prod-api-server.py >/tmp/api.log 2>&1"], check=True)

    # Wait for eBGP convergence
    for _ in range(25):
        rt = dexec(cids["R1-Edge"], "ip route show 172.16.121.0/24")
        if "10.121.12.2" in rt:
            break
        time.sleep(1)
    ver = dexec(cids["NetOps-Oha-Probe"], "/usr/local/bin/oha --version").strip()
    print(f"[setup] FRR eBGP converged & oha live! ({ver})")

if __name__ == "__main__":
    main()
