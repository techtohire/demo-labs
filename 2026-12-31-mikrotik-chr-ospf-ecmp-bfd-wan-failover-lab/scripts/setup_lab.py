#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the 6-node MikroTik CHR 7.25.1 Dual-WAN OSPF ECMP & Native BFD GNS3 lab."""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
LAB_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = LAB_DIR / "configs"


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str):
    subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True)


def push_mikrotik_rsc(port: int, rsc_text: str, name: str):
    s = socket.create_connection(("127.0.0.1", port), timeout=15)
    s.setblocking(False)
    ansi = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
    buf = ""
    stage = 0
    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            d = s.recv(8192)
            if d:
                buf += ansi.sub("", d.decode("utf-8", "ignore"))
        except BlockingIOError:
            pass
        if "Login:" in buf and stage == 0:
            s.sendall(b"admin+ct200w\r"); buf = ""; stage = 1; time.sleep(0.7)
        elif "Password:" in buf and stage == 1:
            s.sendall(b"\r"); buf = ""; stage = 2; time.sleep(0.8)
        elif "software license" in buf.lower():
            s.sendall(b"n\r"); buf = ""; time.sleep(0.6)
        elif "new password:" in buf.lower():
            s.sendall(b"LabPass123!\r"); buf = ""; time.sleep(0.7)
        elif "repeat new password:" in buf.lower():
            s.sendall(b"LabPass123!\r"); buf = ""; time.sleep(0.9)
        elif buf.rstrip().endswith("] >"):
            break
        else:
            time.sleep(0.4)
    s.sendall(b"/ip/dhcp-client/remove [find]\r/ip/address/remove [find]\r")
    time.sleep(0.6)
    for ln in rsc_text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        s.sendall((ln + "\r").encode())
        time.sleep(0.35)
    s.close()
    print(f"  Configured {name} (MikroTik CHR 7.25.1 on :{port})")


def main():
    print("[1/3] Building & starting 6-node MikroTik CHR 7.25.1 Dual-WAN GNS3 lab...")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()
    info = {}
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        info[name] = api("GET", f"/projects/{pid}/nodes/{nid}")

    print("[2/3] Configuring transparent L2 ISP bridges (br0) & Branch-PC / HQ-App endpoints...")
    for isp in ("ISP-Primary", "ISP-Backup"):
        dexec(info[isp]["properties"]["container_id"], "ip link add br0 type bridge && ip link set eth0 master br0 && ip link set eth1 master br0 && ip link set eth0 up && ip link set eth1 up && ip link set br0 up")
    dexec(info["Branch-PC"]["properties"]["container_id"], "ip addr flush dev eth0 && ip addr add 10.70.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.70.10.1")
    dexec(info["HQ-App"]["properties"]["container_id"], "ip addr flush dev eth0 && ip addr add 10.70.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.70.20.1")

    print("[3/3] Pushing RouterOS 7.25.1 OSPF & BFD configs to MT-Branch-R1 and MT-HQ-R2 in parallel...")
    time.sleep(10)
    t1 = threading.Thread(target=push_mikrotik_rsc, args=(int(info["MT-Branch-R1"]["console"]), (CFG_DIR / "mt-branch-r1.rsc").read_text(encoding="utf-8"), "MT-Branch-R1"))
    t2 = threading.Thread(target=push_mikrotik_rsc, args=(int(info["MT-HQ-R2"]["console"]), (CFG_DIR / "mt-hq-r2.rsc").read_text(encoding="utf-8"), "MT-HQ-R2"))
    t1.start(); t2.start(); t1.join(); t2.join()
    print("READY: Dual-WAN OSPF + BFD lab configured! Run 'scripts/run_demo_steps.sh' or 'python3 scripts/verify.py'.")


if __name__ == "__main__":
    main()
