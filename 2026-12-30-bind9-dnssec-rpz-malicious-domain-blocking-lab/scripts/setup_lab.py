#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the 5-node BIND 9.18 DNSSEC + RPZ + MikroTik CHR 7.25.1 GNS3 lab."""
import json
import os
import re
import socket
import subprocess
import sys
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


def push_mikrotik_rsc(port: int, rsc_text: str):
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
    for ln in rsc_text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        s.sendall((ln + "\r").encode())
        time.sleep(0.35)
    s.close()


def main():
    print("[1/4] Building & starting 5-node GNS3 BIND9 DNSSEC + MikroTik CHR topology...")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()
    info = {}
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        info[name] = api("GET", f"/projects/{pid}/nodes/{nid}")

    print("[2/4] Configuring container interfaces (Workstation-Client, BIND9-Validating-Resolver, Auth-DNS nodes)...")
    c_cli = info["Workstation-Client"]["properties"]["container_id"]
    c_res = info["BIND9-Validating-Resolver"]["properties"]["container_id"]
    c_good = info["Auth-DNS-Good-Signed"]["properties"]["container_id"]
    c_bad = info["Auth-DNS-Tampered"]["properties"]["container_id"]
    dexec(c_cli, "ip addr flush dev eth0 && ip addr add 10.199.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.199.10.1 && printf 'nameserver 10.199.20.10\\n' > /etc/resolv.conf")
    dexec(c_res, "ip addr flush dev eth0 && ip addr add 10.199.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.199.20.1")
    dexec(c_good, "ip addr flush dev eth0 && ip addr add 198.51.100.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 198.51.100.1")
    dexec(c_bad, "ip addr flush dev eth0 && ip addr add 198.51.100.20/24 dev eth0 && ip link set eth0 up && ip route replace default via 198.51.100.1")

    print("[3/4] Pushing MikroTik CHR 7.25.1 gateway & port-53 bypass block rules (configs/mikrotik-edge-gw.rsc)...")
    time.sleep(10)
    push_mikrotik_rsc(int(info["MikroTik-Edge-GW"]["console"]), (CFG_DIR / "mikrotik-edge-gw.rsc").read_text(encoding="utf-8"))

    print("[4/4] Copying BIND 9.18 resolver configs (named.conf.options & db.rpz.local)...")
    subprocess.run(["docker", "cp", str(CFG_DIR / "named.conf.options"), f"{c_res}:/etc/bind/named.conf.options"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "db.rpz.local"), f"{c_res}:/etc/bind/db.rpz.local"], check=True)
    print("READY: Sign corp.test/tampered.corp.test with dnssec-keygen -a ECDSAP256SHA256 & dnssec-signzone -n 1, start named -n 1, then run 'scripts/run_demo_steps.sh'.")


if __name__ == "__main__":
    main()
