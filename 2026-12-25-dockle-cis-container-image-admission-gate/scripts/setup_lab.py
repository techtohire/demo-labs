#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-dockle-cis-container-image-admission-gate"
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

    dexec(cids["Edge-FRR-FW"], "if ! which tcpdump >/dev/null 2>&1; then ip link set eth3 up && udhcpc -i eth3 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth3; ip link set eth3 down")
    for nname in ["Build-CI-Runner", "Dockle-Gate", "Prod-Image-Registry"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    # Download dockle v0.4.15 static binary and copy to Dockle-Gate
    url = "https://github.com/goodwithtech/dockle/releases/download/v0.4.15/dockle_0.4.15_Linux-64bit.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        zbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(zbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        binp = Path(td) / "dockle"
        os.chmod(binp, 0o755)
        dcp(binp, cids["Dockle-Gate"], "/usr/local/bin/dockle")

    dexec(cids["Edge-FRR-FW"], """
ip addr flush dev eth0; ip addr add 10.122.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.122.1/24 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 172.16.123.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
""")
    dexec(cids["Build-CI-Runner"], "ip addr flush dev eth0; ip addr add 10.122.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.122.10.1")
    dexec(cids["Dockle-Gate"], "ip addr flush dev eth0; ip addr add 172.16.122.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.122.1")
    dexec(cids["Prod-Image-Registry"], "ip addr flush dev eth0; ip addr add 172.16.123.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.123.1")

    dcp(BASE_DIR / "configs/make-test-images.py", cids["Build-CI-Runner"], "/usr/local/bin/make-test-images.py")
    dexec(cids["Build-CI-Runner"], "python3 /usr/local/bin/make-test-images.py")

    dcp(BASE_DIR / "configs/edge-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-iptables.sh && /usr/local/bin/edge-iptables.sh")

    dcp(BASE_DIR / "configs/prod-registry.py", cids["Prod-Image-Registry"], "/usr/local/bin/prod-registry.py")
    subprocess.run(["docker", "exec", cids["Prod-Image-Registry"], "sh", "-c", "pkill -f '[p]rod-registry.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Prod-Image-Registry"], "sh", "-c", "python3 /usr/local/bin/prod-registry.py >/tmp/prod.log 2>&1"], check=True)

    dcp(BASE_DIR / "configs/dockle-gate.py", cids["Dockle-Gate"], "/usr/local/bin/dockle-gate.py")
    subprocess.run(["docker", "exec", cids["Dockle-Gate"], "sh", "-c", "pkill -f '[d]ockle-gate.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Dockle-Gate"], "sh", "-c", "python3 /usr/local/bin/dockle-gate.py >/tmp/gate.log 2>&1"], check=True)
    time.sleep(2)

    ver = dexec(cids["Dockle-Gate"], "/usr/local/bin/dockle --version").strip()
    print(f"[setup] Air-gapped Dockle CIS Gate live on 172.16.122.10:8080! ({ver})")

if __name__ == "__main__":
    main()
