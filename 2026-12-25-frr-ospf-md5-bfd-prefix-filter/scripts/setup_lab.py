#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions 4 FRRouting routers with OSPF MD5 Auth, BFD sub-second timers & Prefix-List filtering."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-frr-ospf-md5-bfd-prefix-filter")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stdout}\n{res.stderr}")
    return (res.stdout + res.stderr).strip()


def wait_container(cid: str):
    for _ in range(30):
        if subprocess.run(["docker", "exec", cid, "true"], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Container {cid} did not become ready")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found — run scripts/build_gns3_lab.py first!")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    print(f"[setup] Starting FRR routers in {PROJECT_NAME}...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = api("GET", f"/v2/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}
    routers = [
        ("R1-Branch", "r1-branch.conf"),
        ("R2-Core-Primary", "r2-core-primary.conf"),
        ("R3-Core-Backup", "r3-core-backup.conf"),
        ("R4-DC-Edge", "r4-dc-edge.conf"),
    ]
    for name, _ in routers:
        wait_container(cids[name])

    # Install tcpdump on R1-Branch via temporary OOB eth2, then immediately shut OOB DOWN!
    r1 = cids["R1-Branch"]
    if subprocess.run(["docker", "exec", r1, "sh", "-c", "command -v tcpdump >/dev/null 2>&1"]).returncode != 0:
        print("[setup] Installing tcpdump on R1-Branch via temporary OOB eth2...")
        dexec(r1, "ip route flush default || true; ip link set eth2 up && udhcpc -q -n -i eth2 && apk add --no-cache tcpdump")
    print("[setup] Disabling OOB eth2 on R1-Branch (air-gapped verification mode)...")
    dexec(r1, "ip addr flush dev eth2 || true; ip link set eth2 down || true")

    # Ensure ospfd + bfdd daemons are running on all 4 FRR nodes & apply configs cleanly via /tmp/*.conf -> vtysh!
    for name, cfg_file in routers:
        cid = cids[name]
        dexec(
            cid,
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
            "ip link set eth0 up && ip link set eth1 up && "
            "sed -i 's/^ospfd=no/ospfd=yes/; s/^bfdd=no/bfdd=yes/' /etc/frr/daemons && "
            "(pidof ospfd >/dev/null || /usr/lib/frr/ospfd -d -A 127.0.0.1) && "
            "(pidof bfdd >/dev/null || /usr/lib/frr/bfdd -d -A 127.0.0.1)",
        )
        subprocess.run(["docker", "cp", str(CFG_DIR / cfg_file), f"{cid}:/tmp/{cfg_file}"], check=True)
        dexec(cid, f"vtysh < /tmp/{cfg_file} >/dev/null 2>&1 || vtysh < /tmp/{cfg_file}")
        print(f"[setup] Configured {name} ({cfg_file}) with ospfd + bfdd!")

    print("[setup] Waiting for OSPF Area 0 MD5 adjacencies, BFD sessions & routes to converge...")
    for _ in range(30):
        r = dexec(r1, "ip route show 10.46.40.1", check=False)
        b = dexec(r1, "vtysh -c 'show bfd peers json' 2>/dev/null", check=False)
        if "172.16.46.2" in r and b.count('"status":"up"') >= 2:
            break
        time.sleep(1)
    print("[setup] FRRouting diamond fabric ready!")


if __name__ == "__main__":
    main()
