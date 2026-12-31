#!/usr/bin/env python3
import os
import sys
import json
import time
import shutil
import tempfile
import subprocess
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-aerleon-multivendor-yaml-firewall-acl-automation"
AERLEON_SITE = os.environ.get("AERLEON_SITE_PACKAGES", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def dexec(cid, cmd, check=True):
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"cmd failed on {cid}: {cmd}\n{p.stdout}\n{p.stderr}")
    return p


def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", src, f"{cid}:{dst}"], check=True)


def stage_pure_python_aerleon():
    """Stage pure-Python aerleon + absl + yaml + typing_extensions (no glibc .so) for Alpine Python."""
    stage = tempfile.mkdtemp(prefix="aerleon_stage_")
    if AERLEON_SITE and os.path.isdir(AERLEON_SITE):
        site_dir = AERLEON_SITE
    else:
        venv_dir = os.path.join(stage, "venv")
        subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)
        subprocess.run([os.path.join(venv_dir, "bin", "pip"), "install", "-q", "aerleon==1.14.1"], check=True)
        py_lib = os.path.join(venv_dir, "lib")
        py_ver = next(d for d in os.listdir(py_lib) if d.startswith("python"))
        site_dir = os.path.join(py_lib, py_ver, "site-packages")

    out_dir = os.path.join(stage, "aerleon-py")
    os.makedirs(out_dir, exist_ok=True)
    for item in ("aerleon", "absl", "yaml", "typing_extensions.py"):
        src = os.path.join(site_dir, item)
        dst = os.path.join(out_dir, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("*.so", "*.pyd", "__pycache__"))
        elif os.path.isfile(src):
            shutil.copy2(src, dst)
    for entry in os.listdir(site_dir):
        if entry.startswith("aerleon-") and entry.endswith(".dist-info"):
            shutil.copytree(os.path.join(site_dir, entry), os.path.join(out_dir, entry))
    return stage, out_dir


def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{pid}/nodes") if n.get("properties", {}).get("container_id")}

    net_cfg = {
        "NetOps-Aerleon": [
            "ip addr flush dev eth0; ip addr add 10.138.10.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.138.10.1",
        ],
        "Edge-FRR-FW": [
            "ip addr flush dev eth0; ip addr add 10.138.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 172.16.138.1/24 dev eth1; ip link set eth1 up",
            "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up",
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
        ],
        "App-Enclave-Host": [
            "ip addr flush dev eth0; ip addr add 172.16.138.20/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 172.16.138.1",
        ],
        "WAN-Attacker": [
            "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 198.51.100.1",
        ],
    }
    for name, cmds in net_cfg.items():
        for c in cmds:
            dexec(nodes[name], c)

    # Deploy FW apply agent on Edge-FRR-FW (bound ONLY to management IP 10.138.10.1:9000)
    dcp(os.path.join(ROOT, "configs/fw-apply-agent.py"), nodes["Edge-FRR-FW"], "/usr/local/bin/fw-apply-agent.py")
    dexec(nodes["Edge-FRR-FW"], "killall python3 2>/dev/null || true", check=False)
    subprocess.Popen(["docker", "exec", "-d", nodes["Edge-FRR-FW"], "python3", "/usr/local/bin/fw-apply-agent.py"])

    # Deploy App Enclave TCP services (:8080, :8443, :22)
    dcp(os.path.join(ROOT, "configs/app-services.py"), nodes["App-Enclave-Host"], "/usr/local/bin/app-services.py")
    dexec(nodes["App-Enclave-Host"], "killall python3 2>/dev/null || true", check=False)
    subprocess.Popen(["docker", "exec", "-d", nodes["App-Enclave-Host"], "python3", "/usr/local/bin/app-services.py"])

    # Stage pure-Python Aerleon & YAML policies onto NetOps-Aerleon
    stage, py_dir = stage_pure_python_aerleon()
    try:
        dexec(nodes["NetOps-Aerleon"], "rm -rf /opt/aerleon-py /etc/aerleon && mkdir -p /etc/aerleon/out")
        dcp(py_dir, nodes["NetOps-Aerleon"], "/opt/aerleon-py")
        dcp(os.path.join(ROOT, "configs/def"), nodes["NetOps-Aerleon"], "/etc/aerleon/def")
        dcp(os.path.join(ROOT, "configs/pol"), nodes["NetOps-Aerleon"], "/etc/aerleon/pol")
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    time.sleep(2.5)
    check = dexec(nodes["NetOps-Aerleon"], "PYTHONPATH=/opt/aerleon-py python3 -c 'import aerleon; print(aerleon.__file__)'").stdout.strip()
    print("DEPLOYED Aerleon inside NetOps-Aerleon:", check)


if __name__ == "__main__":
    main()
