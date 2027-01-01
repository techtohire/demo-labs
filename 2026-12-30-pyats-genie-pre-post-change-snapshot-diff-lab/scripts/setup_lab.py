#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the 7-node Multi-Vendor Cisco pyATS/Genie (3x IOSv + Arista cEOS) GNS3 lab."""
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
SCR_DIR = Path(__file__).resolve().parent


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str):
    subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True)


def cfg_iosv(port: int, name: str, extra_lines: list[str]):
    s = socket.create_connection(("127.0.0.1", port), timeout=15)
    s.setblocking(False)
    buf = ""
    dl = time.time() + 300
    while time.time() < dl:
        try:
            d = s.recv(8192)
            if d:
                buf += d.decode("utf-8", "ignore")
        except BlockingIOError:
            pass
        if "initial configuration dialog" in buf:
            s.sendall(b"no\r\n"); buf = ""; time.sleep(1.5)
        elif buf.rstrip().endswith(">"):
            s.sendall(b"enable\r\n"); time.sleep(0.5)
        elif re.search(r"[A-Za-z0-9_-]+#\s*$", buf):
            break
        else:
            s.sendall(b"\r\n"); time.sleep(2.0)
    base = [
        "configure terminal",
        f"hostname {name}", "no logging console", "ip domain-name lab.local",
        "username pyats privilege 15 secret LabPyATS2026!",
        "enable secret LabPyATS2026!",
        "crypto key generate rsa modulus 1024",
    ]
    for ln in base:
        s.sendall((ln + "\r\n").encode())
        time.sleep(2.5 if "crypto key" in ln else 0.4)
    for ln in ["ip ssh version 2", "line vty 0 4", " login local", " transport input ssh", "exit"] + extra_lines + ["end", "write memory"]:
        s.sendall((ln + "\r\n").encode())
        time.sleep(0.3)
    time.sleep(2.0)
    s.close()
    print(f"  Configured {name} (Cisco IOSv 15.9.3-M12 on :{port})")


def main():
    print("[1/3] Building & starting 7-node Multi-Vendor pyATS/Genie GNS3 topology...")
    sys.path.insert(0, str(SCR_DIR))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()
    info = {}
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        info[name] = api("GET", f"/projects/{pid}/nodes/{nid}")

    print("[2/3] Configuring PyATS-Runner, Host-A, Host-B, and Arista cEOS Edge-1 (Ethernet4 mgmt)...")
    c_py = info["PyATS-Runner"]["properties"]["container_id"]
    c_edge = info["Edge-1"]["properties"]["container_id"]
    dexec(c_py, "ip addr flush dev eth0 && ip addr add 10.205.0.10/24 dev eth0 && ip link set eth0 up && mkdir -p /lab /root/.ssh")
    subprocess.run(["docker", "cp", str(CFG_DIR / "testbed.yaml"), f"{c_py}:/lab/testbed.yaml"], check=True)
    subprocess.run(["docker", "cp", str(SCR_DIR / "change_gate.py"), f"{c_py}:/lab/change_gate.py"], check=True)
    dexec(info["Host-A"]["properties"]["container_id"], "ip addr flush dev eth0 && ip addr add 10.205.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.205.10.1")
    dexec(info["Host-B"]["properties"]["container_id"], "ip addr flush dev eth0 && ip addr add 10.205.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.205.20.1")

    def _edge():
        for _ in range(90):
            r = subprocess.run(["docker", "exec", c_edge, "FastCli", "-p", "15", "-c", "configure\nip routing\nend"], text=True, capture_output=True)
            st = subprocess.run(["docker", "exec", c_edge, "FastCli", "-p", "15", "-c", "show interfaces status"], text=True, capture_output=True)
            if r.returncode == 0 and "Unavailable" not in r.stdout and "Et4" in st.stdout:
                break
            time.sleep(2.5)
        cmds = "\n".join([
            "configure", "hostname Edge-1", "ip routing",
            "username pyats privilege 15 secret LabPyATS2026!", "management ssh", "  no shutdown",
            "interface Ethernet4", "  no switchport", "  ip address 10.205.0.14/24", "  no shutdown",
            "interface Ethernet1", "  no switchport", "  ip address 10.205.21.2/30", "  ip ospf network point-to-point", "  ip ospf area 0.0.0.0", "  no shutdown",
            "interface Ethernet2", "  no switchport", "  ip address 10.205.22.2/30", "  ip ospf network point-to-point", "  ip ospf area 0.0.0.0", "  no shutdown",
            "interface Ethernet3", "  no switchport", "  ip address 10.205.20.1/24", "  ip ospf area 0.0.0.0", "  no shutdown",
            "router ospf 1", "  router-id 10.205.255.4", "  passive-interface Ethernet3", "end", "write memory",
        ])
        subprocess.run(["docker", "exec", c_edge, "FastCli", "-p", "15", "-c", cmds], check=True)
        print("  Configured Edge-1 (Arista cEOS 4.37.0F, Ethernet4=10.205.0.14)")

    print("[3/3] Booting & configuring 3x Cisco IOSv + Arista cEOS in parallel...")
    dist_l = [
        "interface GigabitEthernet0/0", " ip address 10.205.0.11 255.255.255.0", " no shutdown",
        "interface GigabitEthernet0/1", " ip address 10.205.11.1 255.255.255.252", " ip ospf network point-to-point", " ip ospf 1 area 0", " no shutdown",
        "interface GigabitEthernet0/2", " ip address 10.205.12.1 255.255.255.252", " ip ospf network point-to-point", " ip ospf 1 area 0", " no shutdown",
        "interface GigabitEthernet0/3", " ip address 10.205.10.1 255.255.255.0", " ip ospf 1 area 0", " no shutdown",
        "router ospf 1", " router-id 10.205.255.1", " passive-interface GigabitEthernet0/3",
    ]
    c1_l = [
        "interface GigabitEthernet0/0", " ip address 10.205.0.12 255.255.255.0", " no shutdown",
        "interface GigabitEthernet0/1", " ip address 10.205.11.2 255.255.255.252", " ip ospf network point-to-point", " ip ospf 1 area 0", " no shutdown",
        "interface GigabitEthernet0/2", " ip address 10.205.21.1 255.255.255.252", " ip ospf network point-to-point", " ip ospf 1 area 0", " no shutdown",
        "router ospf 1", " router-id 10.205.255.2",
    ]
    c2_l = [
        "interface GigabitEthernet0/0", " ip address 10.205.0.13 255.255.255.0", " no shutdown",
        "interface GigabitEthernet0/1", " ip address 10.205.12.2 255.255.255.252", " ip ospf network point-to-point", " ip ospf 1 area 0", " no shutdown",
        "interface GigabitEthernet0/2", " ip address 10.205.22.1 255.255.255.252", " ip ospf network point-to-point", " ip ospf 1 area 0", " no shutdown",
        "router ospf 1", " router-id 10.205.255.3",
    ]
    ts = [
        threading.Thread(target=_edge),
        threading.Thread(target=cfg_iosv, args=(int(info["Dist-1"]["console"]), "Dist-1", dist_l)),
        threading.Thread(target=cfg_iosv, args=(int(info["Core-1"]["console"]), "Core-1", c1_l)),
        threading.Thread(target=cfg_iosv, args=(int(info["Core-2"]["console"]), "Core-2", c2_l)),
    ]
    for t in ts: t.start()
    for t in ts: t.join()
    print("READY: Multi-vendor pyATS/Genie ring provisioned! Run 'scripts/run_demo_steps.sh' next.")


if __name__ == "__main__":
    main()
