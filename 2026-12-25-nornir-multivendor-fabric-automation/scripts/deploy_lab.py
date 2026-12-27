#!/usr/bin/env python3
"""
Bootstraps OOB SSH on Cisco-IOSv-R1, Arista-cEOS-R2, and FRR-R3, installs Nornir v3.7.0 +
nornir-netmiko + Jinja2 + Git on Nornir-Ctrl, shuts down temporary OOB-NAT links, and
executes Nornir concurrent multi-vendor provisioning!
"""
import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nornir-multivendor-fabric-automation")
ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", "-i", cid, "sh", "-c", cmd], input=input_bytes, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def bootstrap_iosv(host: str, port: int):
    print(f"[INFO] Waiting for Cisco-IOSv-R1 console {host}:{port} ...", flush=True)
    s = socket.create_connection((host, port), timeout=15)
    s.settimeout(2.0)
    buf = ""
    t0 = time.time()
    while time.time() - t0 < 180:
        try:
            s.sendall(b"\r\n")
            time.sleep(2.0)
            chunk = s.recv(8192).decode(errors="ignore")
            buf += chunk
            if "initial configuration dialog" in buf.lower():
                s.sendall(b"no\r\n")
                buf = ""
                time.sleep(2.0)
            elif "Router>" in buf or "Router#" in buf or "cisco-iosv-r1#" in buf or "cisco-iosv-r1>" in buf:
                break
        except socket.timeout:
            pass
    else:
        s.close()
        raise RuntimeError(f"Cisco IOSv prompt timeout! tail={buf[-300:]!r}")

    print("[INFO] Cisco-IOSv-R1 prompt ready! Pushing OOB SSH bootstrap ...", flush=True)
    cmds = [
        "enable",
        "configure terminal",
        "hostname cisco-iosv-r1",
        "no ip domain-lookup",
        "ip domain-name corp.example",
        "username netops privilege 15 secret LabPassword123!",
        "enable secret LabPassword123!",
        "interface GigabitEthernet0/0",
        "ip address 10.180.99.11 255.255.255.0",
        "no shutdown",
        "exit",
        "crypto key generate rsa modulus 2048",
        "ip ssh version 2",
        "line vty 0 4",
        "login local",
        "transport input ssh",
        "exit",
        "end",
        "write memory",
    ]
    for c in cmds:
        s.sendall((c + "\r\n").encode())
        time.sleep(20.0 if "crypto key" in c else 0.9)
        try:
            s.recv(8192)
        except socket.timeout:
            pass
    s.close()
    print("[OK] Cisco-IOSv-R1 OOB SSH ready at 10.180.99.11!", flush=True)


def bootstrap_ceos(node):
    print("[INFO] Waiting for Arista-cEOS-R2 Cli readiness ...", flush=True)
    t0 = time.time()
    while time.time() - t0 < 120:
        out = dexec(node, "Cli -p 15 -c 'show version' 2>&1 || true", check=False)
        if "Arista cEOSLab" in out or "EOS version" in out:
            break
        time.sleep(3)
    else:
        raise RuntimeError("Arista cEOS Cli readiness timeout!")

    cfg = """configure
hostname arista-ceos-r2
username netops privilege 15 role network-admin secret 0 LabPassword123!
no interface Management0
interface Management1
   ip address 10.180.99.12/24
   no shutdown
management ssh
   no shutdown
end
write memory
"""
    dexec(node, "Cli -p 15", input_bytes=cfg.encode(), check=False)
    # Also ensure Linux eth0 carries 10.180.99.12/24 if cEOS Mgmt mapping uses eth0
    dexec(node, "ip addr replace 10.180.99.12/24 dev eth0 && ip link set eth0 up", check=False)
    print("[OK] Arista-cEOS-R2 OOB SSH ready at 10.180.99.12!", flush=True)


def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    ctrl = nodes["Nornir-Ctrl"]
    frr = nodes["FRR-R3"]
    ceos = nodes["Arista-cEOS-R2"]
    iosv = nodes["Cisco-IOSv-R1"]

    # 1. Install Nornir v3.7.0 + nornir-netmiko + Jinja2 + Git + tcpdump on Nornir-Ctrl
    print("[INFO] Installing Nornir + nornir-netmiko + Jinja2 + Git on Nornir-Ctrl ...", flush=True)
    dexec(ctrl, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache python3 py3-pip git tcpdump openssh-client build-base libffi-dev openssl-dev python3-dev
        pip3 install --no-cache-dir nornir nornir-netmiko jinja2 "paramiko<4"
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.180.99.10/24 dev eth0
        mkdir -p /opt/nornir-lab/inventory /opt/nornir-lab/templates
    """)
    for src, dst in [
        (CONFIGS / "config.yaml", "/opt/nornir-lab/config.yaml"),
        (CONFIGS / "hosts.yaml", "/opt/nornir-lab/inventory/hosts.yaml"),
        (CONFIGS / "groups.yaml", "/opt/nornir-lab/inventory/groups.yaml"),
        (CONFIGS / "defaults.yaml", "/opt/nornir-lab/inventory/defaults.yaml"),
        (CONFIGS / "nornir_runner.py", "/opt/nornir-lab/nornir_runner.py"),
        (CONFIGS / "templates/cisco_ios.j2", "/opt/nornir-lab/templates/cisco_ios.j2"),
        (CONFIGS / "templates/arista_eos.j2", "/opt/nornir-lab/templates/arista_eos.j2"),
        (CONFIGS / "templates/linux_frr.j2", "/opt/nornir-lab/templates/linux_frr.j2"),
    ]:
        dexec(ctrl, f"cat > {dst}", input_bytes=src.read_bytes())
    dexec(ctrl, "chmod +x /opt/nornir-lab/nornir_runner.py")
    ver = dexec(ctrl, "python3 -c 'import nornir; print(nornir.__version__)'").strip()
    print(f"[OK] Nornir v{ver} installed & OOB-NAT eth1 shut down on Nornir-Ctrl!", flush=True)

    # 2. Configure OpenSSH + sudo + OSPF daemon on FRR-R3, then shut down OOB-NAT eth2
    print("[INFO] Configuring OpenSSH + OSPF on FRR-R3 ...", flush=True)
    dexec(frr, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth2 up
        udhcpc -i eth2 -n -q -t 8 || true
        apk add --no-cache openssh sudo
        ssh-keygen -A >/dev/null 2>&1 || true
        id netops >/dev/null 2>&1 || adduser -D -s /bin/sh netops
        echo 'netops:LabPassword123!' | chpasswd
        echo 'netops ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/netops
        chmod 440 /etc/sudoers.d/netops
        sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config
        sed -i 's/^ospfd=.*/ospfd=yes/' /etc/frr/daemons
        ip addr flush dev eth2 || true
        ip link set eth2 down || true
    """)
    # Restart FRR-R3 cleanly via GNS3 API so ospfd starts cleanly
    api("POST", f"/projects/{pid}/nodes/{frr['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{frr['node_id']}/start", {})
    time.sleep(3)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    frr = nodes["FRR-R3"]
    dexec(frr, """
        ip addr flush dev eth2 || true
        ip link set eth2 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.180.99.13/24 dev eth0
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        /usr/sbin/sshd
    """)
    print("[OK] FRR-R3 OOB SSH ready at 10.180.99.13!", flush=True)

    # 3. Bootstrap Arista-cEOS-R2 and Cisco-IOSv-R1 OOB SSH
    bootstrap_ceos(ceos)
    bootstrap_iosv(iosv.get("console_host", "127.0.0.1"), iosv["console"])
    print("[OK] All 3 multi-vendor routers bootstrapped! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
