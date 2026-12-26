#!/usr/bin/env python3
"""Day-0 OOB eAPI bootstrap for Arista cEOS Spine-Leaf fabric + NAPALM controller setup.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/bootstrap_lab.py
"""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-napalm-ceos-ebgp-fabric")
EAPI_USER = os.environ.get("LAB_EAPI_USER", "netadmin")
EAPI_PASS = os.environ.get("LAB_EAPI_PASS", "NapalmLab2026!")
ROOT = pathlib.Path(__file__).resolve().parent.parent


def api_get(path: str):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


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


def dwrite(cid: str, local_path: pathlib.Path, remote_path: str):
    res = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", f"cat > '{remote_path}'"],
        input=local_path.read_bytes(),
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"dwrite {remote_path} failed: {res.stderr.decode()}")


def bootstrap_ceos_eapi(name: str, cid: str, mgmt_ip: str):
    print(f"[+] Waiting for Arista {name} Cli readiness & enabling eAPI ({mgmt_ip}/24)...", flush=True)
    for _ in range(30):
        chk = subprocess.run(["docker", "exec", cid, "Cli", "-p", "15", "-c", "show version"], capture_output=True, text=True)
        if chk.returncode == 0 and "Arista" in chk.stdout:
            break
        time.sleep(2)
    else:
        raise RuntimeError(f"{name} Cli did not become ready")

    dexec(cid, f"ip addr flush dev eth0 && ip addr add {mgmt_ip}/24 dev eth0 && ip link set eth0 up")
    cmds = f"""enable
configure terminal
hostname {name}
username {EAPI_USER} privilege 15 role network-admin secret {EAPI_PASS}
aaa authorization exec default local
management api http-commands
   protocol http
   protocol https
   no shutdown
exit
end
write memory
"""
    res = subprocess.run(["docker", "exec", "-i", cid, "Cli", "-p", "15"], input=cmds, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"eAPI bootstrap failed on {name}: {res.stderr}")
    print(f"    [OK] {name} eth0={mgmt_ip}/24 eAPI enabled", flush=True)


def setup_controller(cid: str):
    print("[+] Preparing NAPALM-Ctrl (10.98.0.10/24) with NAPALM + pyeapi...", flush=True)
    dexec(cid, "ip addr flush dev eth0 && ip addr add 10.98.0.10/24 dev eth0 && ip link set eth0 up")
    has_napalm = dexec(cid, "python3 -c 'import napalm, pyeapi'", check=False).returncode == 0
    if not has_napalm:
        dexec(cid, "ip link set eth1 up && udhcpc -i eth1 -q -n -t 8 >/dev/null")
        dexec(cid, "apk update >/dev/null && apk add --no-cache py3-pip py3-cryptography py3-bcrypt py3-pynacl py3-yaml py3-lxml py3-cffi gcc musl-dev python3-dev libffi-dev >/dev/null")
        dexec(cid, "pip3 install --no-cache-dir --upgrade 'pyparsing>=3' 'paramiko<4' napalm >/dev/null")
    ver = dexec(cid, "python3 -c 'import napalm; print(napalm.__version__)'").stdout.strip()
    print(f"    [OK] NAPALM {ver} ready in NAPALM-Ctrl")

    dexec(cid, "mkdir -p /opt/napalm-lab/configs/candidates /opt/napalm-lab/scripts /opt/napalm-lab/outputs")
    for cfg in ["SPINE-1.cfg", "LEAF-1.cfg", "LEAF-2.cfg"]:
        dwrite(cid, ROOT / "configs" / "candidates" / cfg, f"/opt/napalm-lab/configs/candidates/{cfg}")
    dwrite(cid, ROOT / "configs" / "compliance-spine1.yaml", "/opt/napalm-lab/configs/compliance-spine1.yaml")
    dwrite(cid, ROOT / "scripts" / "napalm_workflow.py", "/opt/napalm-lab/scripts/napalm_workflow.py")
    dexec(cid, "chmod +x /opt/napalm-lab/scripts/napalm_workflow.py")


def main():
    pid, nodes = get_nodes()
    print(f"[+] Bootstrapping Demo 6 ({PROJECT_NAME}, {pid})")
    setup_controller(nodes["NAPALM-Ctrl"]["properties"]["container_id"])
    bootstrap_ceos_eapi("SPINE-1", nodes["SPINE-1"]["properties"]["container_id"], "10.98.0.11")
    bootstrap_ceos_eapi("LEAF-1",  nodes["LEAF-1"]["properties"]["container_id"],  "10.98.0.21")
    bootstrap_ceos_eapi("LEAF-2",  nodes["LEAF-2"]["properties"]["container_id"],  "10.98.0.22")
    print("[OK] All 3 Arista cEOS fabric switches bootstrapped with eAPI. Ready for NAPALM!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
