#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-kubeconform-k8s-gitops-schema-admission-gate"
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
    for nname in ["GitOps-CI-Runner", "Kubeconform-Gate", "Prod-Cluster-API"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    # Download kubeconform v0.8.0 static binary and warm offline JSON schema cache on host
    url = "https://github.com/yannh/kubeconform/releases/download/v0.8.0/kubeconform-linux-amd64.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        zbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(zbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        binp = Path(td) / "kubeconform"
        os.chmod(binp, 0o755)
        cache = Path(td) / "cache"
        cache.mkdir()
        subprocess.run([str(binp), "-strict", "-cache", str(cache), str(BASE_DIR / "configs/valid-netpol-svc.yaml")], check=True, capture_output=True)
        dcp(binp, cids["Kubeconform-Gate"], "/usr/local/bin/kubeconform")
        dexec(cids["Kubeconform-Gate"], "mkdir -p /etc/kubeconform")
        dcp(cache, cids["Kubeconform-Gate"], "/etc/kubeconform/cache")

    dexec(cids["Edge-FRR-FW"], """
ip addr flush dev eth0; ip addr add 10.125.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.125.1/24 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 172.16.126.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
""")
    dexec(cids["GitOps-CI-Runner"], "ip addr flush dev eth0; ip addr add 10.125.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.125.10.1")
    dexec(cids["Kubeconform-Gate"], "ip addr flush dev eth0; ip addr add 172.16.125.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.125.1")
    dexec(cids["Prod-Cluster-API"], "ip addr flush dev eth0; ip addr add 172.16.126.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.126.1")

    dexec(cids["GitOps-CI-Runner"], "mkdir -p /opt/manifests")
    for fn in ["bad-strict-netpol.yaml", "bad-type-service.yaml", "valid-netpol-svc.yaml"]:
        dcp(BASE_DIR / "configs" / fn, cids["GitOps-CI-Runner"], f"/opt/manifests/{fn}")

    dcp(BASE_DIR / "configs/edge-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-iptables.sh && /usr/local/bin/edge-iptables.sh")

    dcp(BASE_DIR / "configs/prod-cluster-api.py", cids["Prod-Cluster-API"], "/usr/local/bin/prod-cluster-api.py")
    subprocess.run(["docker", "exec", cids["Prod-Cluster-API"], "sh", "-c", "pkill -f '[p]rod-cluster-api.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Prod-Cluster-API"], "sh", "-c", "python3 /usr/local/bin/prod-cluster-api.py >/tmp/prod.log 2>&1"], check=True)

    dcp(BASE_DIR / "configs/kubeconform-gate.py", cids["Kubeconform-Gate"], "/usr/local/bin/kubeconform-gate.py")
    subprocess.run(["docker", "exec", cids["Kubeconform-Gate"], "sh", "-c", "pkill -f '[k]ubeconform-gate.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Kubeconform-Gate"], "sh", "-c", "python3 /usr/local/bin/kubeconform-gate.py >/tmp/gate.log 2>&1"], check=True)
    time.sleep(2)

    ver = dexec(cids["Kubeconform-Gate"], "/usr/local/bin/kubeconform -v").strip()
    print(f"[setup] Air-gapped Kubeconform Gate live on 172.16.125.10:8080! (kubeconform {ver})")

if __name__ == "__main__":
    main()
