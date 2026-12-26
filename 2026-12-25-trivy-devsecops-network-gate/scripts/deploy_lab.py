#!/usr/bin/env python3
"""Deploy Router-FW, Git-Artifact-Srv, Prod-Server, Dev-Workstation, and Trivy v0.77.0 Gate.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-trivy-devsecops-network-gate")
TRIVY_URL = "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api_get(path: str):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}", data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def get_nodes():
    projects = api_get("/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found. Run scripts/build_gns3_lab.py first.")
    nodes = api_get(f"/v2/projects/{proj['project_id']}/nodes")
    return proj["project_id"], {n["name"]: n for n in nodes}


def dexec(cid: str, cmd: str, check: bool = True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stderr}")
    return res


def dwrite(cid: str, data: bytes, remote_path: str):
    res = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", f"cat > '{remote_path}'"],
        input=data,
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"dwrite {remote_path} failed: {res.stderr.decode()}")


def pack_bundle(src_dir: pathlib.Path) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tf:
        tmp = pathlib.Path(tf.name)
    try:
        with tarfile.open(tmp, "w:gz") as tar:
            for item in sorted(src_dir.iterdir()):
                tar.add(item, arcname=item.name)
        return tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)


def main():
    pid, nodes = get_nodes()
    print(f"[+] Deploying Demo 7 (Trivy v0.77.0 DevSecOps Network Gate) to {PROJECT_NAME} ({pid})")

    # 1. Configure Router-FW FRR + nftables zone policy
    fw = nodes["Router-FW"]
    cid_fw = fw["properties"]["container_id"]
    print("[+] Configuring Router-FW (10.70.10.1, 10.70.20.1, 10.70.30.1)...")
    dwrite(cid_fw, (CONFIGS / "Router-FW-frr.conf").read_bytes(), "/etc/frr/frr.conf")
    dexec(cid_fw, "chown frr:frr /etc/frr/frr.conf && chmod 640 /etc/frr/frr.conf")
    api_post(f"/v2/projects/{pid}/nodes/{fw['node_id']}/stop", {})
    time.sleep(1)
    api_post(f"/v2/projects/{pid}/nodes/{fw['node_id']}/start", {})
    time.sleep(4)
    dexec(cid_fw, "sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true")

    if dexec(cid_fw, "which nft", check=False).returncode != 0:
        dexec(cid_fw, "ip link set eth3 up && udhcpc -i eth3 -q -n -t 8 >/dev/null")
        dexec(cid_fw, "apk update >/dev/null && apk add --no-cache nftables >/dev/null")
        dexec(cid_fw, "ip route del default dev eth3 2>/dev/null || true", check=False)
    dwrite(cid_fw, (CONFIGS / "Router-FW-nftables.sh").read_bytes(), "/root/Router-FW-nftables.sh")
    dexec(cid_fw, "chmod +x /root/Router-FW-nftables.sh && /root/Router-FW-nftables.sh")

    # 2. Configure Git-Artifact-Srv (10.70.20.10/24:8080)
    cid_art = nodes["Git-Artifact-Srv"]["properties"]["container_id"]
    print("[+] Configuring Git-Artifact-Srv (10.70.20.10/24, HTTP/8080)...")
    dexec(cid_art, "ip addr flush dev eth0 && ip addr add 10.70.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.70.20.1")
    dwrite(cid_art, (CONFIGS / "artifact-server.py").read_bytes(), "/root/artifact-server.py")
    dexec(cid_art, "pkill -f '[a]rtifact-server.py' || true", check=False)
    dexec(cid_art, "nohup python3 /root/artifact-server.py >/var/log/artifact.log 2>&1 &")

    # 3. Configure Prod-Server (10.70.30.10/24:9000)
    cid_prod = nodes["Prod-Server"]["properties"]["container_id"]
    print("[+] Configuring Prod-Server (10.70.30.10/24, HTTP/9000)...")
    dexec(cid_prod, "ip addr flush dev eth0 && ip addr add 10.70.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.70.30.1")
    dwrite(cid_prod, (CONFIGS / "prod-deploy-server.py").read_bytes(), "/root/prod-deploy-server.py")
    dexec(cid_prod, "rm -f /var/lib/prod-release.json; pkill -f '[p]rod-deploy-server.py' || true", check=False)
    dexec(cid_prod, "nohup python3 /root/prod-deploy-server.py >/var/log/prod.log 2>&1 &")

    # 4. Configure Dev-Workstation (10.70.10.10/24) and stage both release bundles
    cid_dev = nodes["Dev-Workstation"]["properties"]["container_id"]
    print("[+] Configuring Dev-Workstation (10.70.10.10/24) with v1-insecure & v1-hardened IaC bundles...")
    dexec(cid_dev, "ip addr flush dev eth0 && ip addr add 10.70.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.70.10.1")
    dexec(cid_dev, "mkdir -p /opt/releases")
    dwrite(cid_dev, pack_bundle(CONFIGS / "bundles" / "v1-insecure"), "/opt/releases/v1-insecure.tar.gz")
    dwrite(cid_dev, pack_bundle(CONFIGS / "bundles" / "v1-hardened"), "/opt/releases/v1-hardened.tar.gz")

    # 5. Configure Trivy-Gate (10.70.20.20/24) and install Trivy v0.77.0 via OOB-NAT
    cid_trivy = nodes["Trivy-Gate"]["properties"]["container_id"]
    print("[+] Configuring Trivy-Gate (10.70.20.20/24) and installing Trivy v0.77.0...")
    dexec(cid_trivy, "ip addr flush dev eth0 && ip addr add 10.70.20.20/24 dev eth0 && ip link set eth0 up")
    if dexec(cid_trivy, "test -x /usr/local/bin/trivy", check=False).returncode != 0:
        dexec(cid_trivy, "ip route del default 2>/dev/null || true", check=False)
        dexec(cid_trivy, "ip link set eth1 up && udhcpc -i eth1 -q -n -t 8 >/dev/null")
        dexec(cid_trivy, "apk update >/dev/null && apk add --no-cache curl ca-certificates >/dev/null")
        dexec(cid_trivy, f"curl -sSL '{TRIVY_URL}' -o /tmp/trivy.tar.gz && tar -xzf /tmp/trivy.tar.gz -C /usr/local/bin trivy && chmod +x /usr/local/bin/trivy && rm -f /tmp/trivy.tar.gz")
    dexec(cid_trivy, "ip route del default dev eth1 2>/dev/null || true && ip route replace default via 10.70.20.1 dev eth0")
    ver = dexec(cid_trivy, "/usr/local/bin/trivy --version | head -n 1").stdout.strip()
    print(f"    [OK] {ver} installed in Trivy-Gate")
    dexec(cid_trivy, "mkdir -p /opt/trivy-gate/reports")
    dwrite(cid_trivy, (ROOT / "scripts" / "trivy_gate_pipeline.py").read_bytes(), "/opt/trivy-gate/trivy_gate_pipeline.py")
    print("[OK] Demo 7 deployment complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
