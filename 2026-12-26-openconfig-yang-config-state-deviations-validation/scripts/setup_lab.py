#!/usr/bin/env python3
import os
import sys
import json
import time
import shutil
import tarfile
import tempfile
import subprocess
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-openconfig-yang-config-state-deviations-validation"
GNMIC_URL = os.environ.get(
    "GNMIC_URL",
    "https://github.com/openconfig/gnmic/releases/download/v0.50.0/gnmic_0.50.0_Linux_x86_64.tar.gz",
)
GNMIC_LOCAL = os.environ.get("GNMIC_BIN", "")
OC_MODELS_LOCAL = os.environ.get("OC_MODELS_DIR", "")
OC_VENV_LOCAL = os.environ.get("OC_VENV_DIR", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def dexec(cid, cmd, check=True, timeout=60):
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"cmd failed on {cid}: {cmd}\n{p.stdout}\n{p.stderr}")
    return p


def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", src, f"{cid}:{dst}"], check=True)


def wait_for_ceos(name, cid):
    print(f"Waiting for {name} FastCli readiness...")
    for i in range(60):
        p = subprocess.run(["docker", "exec", cid, "FastCli", "-p", "15", "-c", "show version"], capture_output=True, text=True)
        if p.returncode == 0 and "cEOS" in p.stdout:
            print(f"  {name} ready after {i*2}s")
            return
        time.sleep(2)
    raise RuntimeError(f"{name} did not become ready in time")


def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    nodes = {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }

    # 1. Configure Linux nodes
    net_cfg = {
        "NetOps-YANG-Controller": [
            "ip addr flush dev eth0; ip addr add 10.140.10.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.140.10.1",
        ],
        "Edge-FRR-FW": [
            "ip addr flush dev eth0; ip addr add 10.140.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.140.20.1/24 dev eth1; ip link set eth1 up",
            "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up",
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
        ],
        "WAN-Attacker": [
            "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 198.51.100.1",
        ],
    }
    for name, cmds in net_cfg.items():
        for c in cmds:
            dexec(nodes[name], c)

    dcp(os.path.join(ROOT, "configs/edge-fw-iptables.sh"), nodes["Edge-FRR-FW"], "/tmp/edge-fw-iptables.sh")
    dexec(nodes["Edge-FRR-FW"], "chmod +x /tmp/edge-fw-iptables.sh && /tmp/edge-fw-iptables.sh")

    # 2. Stage gnmic v0.50.0 + pyang + yangson + official OpenConfig YANG modules onto NetOps-YANG-Controller
    gnmic_bin = GNMIC_LOCAL if (GNMIC_LOCAL and os.path.exists(GNMIC_LOCAL)) else "/tmp/gnmic-v0.50.0-amd64"
    if not os.path.exists(gnmic_bin):
        print("Downloading gnmic v0.50.0...")
        with tempfile.TemporaryDirectory() as td:
            tgz = os.path.join(td, "gnmic.tar.gz")
            urllib.request.urlretrieve(GNMIC_URL, tgz)
            with tarfile.open(tgz) as tf:
                tf.extract("gnmic", td)
            os.replace(os.path.join(td, "gnmic"), gnmic_bin)
            os.chmod(gnmic_bin, 0o755)

    dcp(gnmic_bin, nodes["NetOps-YANG-Controller"], "/usr/local/bin/gnmic")
    dexec(nodes["NetOps-YANG-Controller"], "chmod +x /usr/local/bin/gnmic && mkdir -p /opt/openconfig/models /opt/oc-venv/bin")

    stage = tempfile.mkdtemp(prefix="oc_stage_")
    try:
        if OC_VENV_LOCAL and os.path.isdir(OC_VENV_LOCAL):
            venv_dir = OC_VENV_LOCAL
        else:
            venv_dir = os.path.join(stage, "venv")
            subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)
            subprocess.run([os.path.join(venv_dir, "bin", "pip"), "install", "-q", "pyang", "yangson"], check=True)
        py_lib = os.path.join(venv_dir, "lib")
        py_ver = next(d for d in os.listdir(py_lib) if d.startswith("python"))
        site_dir = os.path.join(py_lib, py_ver, "site-packages")
        out_py = os.path.join(stage, "site")
        shutil.copytree(site_dir, out_py, ignore=shutil.ignore_patterns("*.so", "__pycache__", "pip*", "setuptools*"))
        # Stage Alpine musllinux cp310 lxml wheel so pyang runs natively inside FRR-Docker Python 3.10
        lxml_dir = os.path.join(stage, "lxml_whl")
        os.makedirs(lxml_dir, exist_ok=True)
        subprocess.run([
            os.path.join(venv_dir, "bin", "pip"), "download", "-q",
            "--only-binary=:all:", "--platform", "musllinux_1_2_x86_64",
            "--python-version", "310", "--dest", lxml_dir, "lxml"
        ], check=True)
        import zipfile
        whl = next(os.path.join(lxml_dir, f) for f in os.listdir(lxml_dir) if f.endswith(".whl"))
        with zipfile.ZipFile(whl) as zf:
            zf.extractall(out_py)
        dexec(nodes["NetOps-YANG-Controller"], "rm -rf /opt/oc-venv/site")
        dcp(out_py, nodes["NetOps-YANG-Controller"], "/opt/oc-venv/site")
        dexec(
            nodes["NetOps-YANG-Controller"],
            "printf '#!/usr/bin/env python3\\nimport sys; sys.path.insert(0, \"/opt/oc-venv/site\"); from pyang.scripts import pyang_tool; pyang_tool.run()\\n' > /opt/oc-venv/bin/pyang && chmod +x /opt/oc-venv/bin/pyang",
        )
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    models_src = OC_MODELS_LOCAL if (OC_MODELS_LOCAL and os.path.isdir(OC_MODELS_LOCAL)) else os.path.join(ROOT, "configs/models")
    for fn in os.listdir(models_src):
        if fn.endswith(".yang"):
            dcp(os.path.join(models_src, fn), nodes["NetOps-YANG-Controller"], f"/opt/openconfig/models/{fn}")
    dcp(os.path.join(ROOT, "configs/corp-ceos-interfaces-deviations.yang"), nodes["NetOps-YANG-Controller"], "/opt/openconfig/models/corp-ceos-interfaces-deviations.yang")
    dcp(os.path.join(ROOT, "configs/yang-validate.py"), nodes["NetOps-YANG-Controller"], "/usr/local/bin/yang-validate.py")
    dexec(nodes["NetOps-YANG-Controller"], "chmod +x /usr/local/bin/yang-validate.py")

    # 3. Configure BOTH Arista-cEOS1 (AS 65401) & Arista-cEOS2 (AS 65402)
    for rname, ip_mgmt, cfg_rel in [
        ("Arista-cEOS1", "10.140.20.11/24", "configs/arista-ceos1.cfg"),
        ("Arista-cEOS2", "10.140.20.12/24", "configs/arista-ceos2.cfg"),
    ]:
        cid = nodes[rname]
        wait_for_ceos(rname, cid)
        dexec(cid, f"ip addr flush dev eth0; ip addr add {ip_mgmt} dev eth0; ip link set eth0 up; ip route replace 10.140.10.0/24 via 10.140.20.1; ip route replace 198.51.100.0/24 via 10.140.20.1")
        cli_blob = "configure terminal\n" + open(os.path.join(ROOT, cfg_rel)).read() + "\nwrite memory\n"
        p = subprocess.run(["docker", "exec", "-i", cid, "FastCli", "-p", "15"], input=cli_blob, capture_output=True, text=True, timeout=60)
        print(f"  {rname} config push rc={p.returncode}")

    # 4. Wait for eBGP between Arista-cEOS1 (AS 65401) and Arista-cEOS2 (AS 65402) to reach Established
    print("Waiting for Arista cEOS eBGP (AS 65401 <-> AS 65402)...")
    for i in range(40):
        p = subprocess.run(["docker", "exec", nodes["Arista-cEOS1"], "FastCli", "-p", "15", "-c", "show ip bgp summary"], capture_output=True, text=True)
        if "172.16.140.2" in p.stdout and "Estab" in p.stdout:
            print(f"  eBGP ESTABLISHED after {i*2}s!")
            break
        time.sleep(2)
    print("SETUP COMPLETE!")


if __name__ == "__main__":
    main()
