#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-openbao-dynamic-pki-transit-secrets-gateway"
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

    dexec(cids["Edge-FRR-FW"], "if ! which tcpdump >/dev/null 2>&1; then ip route del default 2>/dev/null || true; ip link set eth3 up && udhcpc -i eth3 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth3; ip link set eth3 down")
    for nname in ["App-Workload", "OpenBao-Secrets-GW", "WAN-Attacker"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    url = "https://github.com/openbao/openbao/releases/download/v2.7.4/openbao_2.7.4_linux_amd64.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        zbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(zbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        binp = Path(td) / "bao"
        os.chmod(binp, 0o755)
        dcp(binp, cids["OpenBao-Secrets-GW"], "/usr/local/bin/bao")

    dexec(cids["Edge-FRR-FW"], """
ip addr flush dev eth0; ip addr add 10.132.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.132.1/24 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
""")
    dexec(cids["App-Workload"], "ip addr flush dev eth0; ip addr add 10.132.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.132.10.1")
    dexec(cids["OpenBao-Secrets-GW"], "ip addr flush dev eth0; ip addr add 172.16.132.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.132.1")
    dexec(cids["WAN-Attacker"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(BASE_DIR / "configs/edge-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-iptables.sh && /usr/local/bin/edge-iptables.sh")

    dexec(cids["OpenBao-Secrets-GW"], "mkdir -p /etc/openbao")
    dcp(BASE_DIR / "configs/netops-app-policy.hcl", cids["OpenBao-Secrets-GW"], "/etc/openbao/netops-app-policy.hcl")
    dcp(BASE_DIR / "configs/bootstrap-openbao.sh", cids["OpenBao-Secrets-GW"], "/usr/local/bin/bootstrap-openbao.sh")
    subprocess.run(["docker", "exec", cids["OpenBao-Secrets-GW"], "sh", "-c", "pkill -f '[b]ao server' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["OpenBao-Secrets-GW"], "sh", "-c", "/usr/local/bin/bao server -dev -dev-root-token-id=lab-root-token -dev-listen-address=172.16.132.10:8200 >/tmp/bao.log 2>&1"], check=True)
    time.sleep(2)
    out = dexec(cids["OpenBao-Secrets-GW"], "chmod +x /usr/local/bin/bootstrap-openbao.sh && /usr/local/bin/bootstrap-openbao.sh").strip()
    ver = dexec(cids["OpenBao-Secrets-GW"], "/usr/local/bin/bao version").strip()
    print(f"[setup] {out} ({ver})")

if __name__ == "__main__":
    main()
