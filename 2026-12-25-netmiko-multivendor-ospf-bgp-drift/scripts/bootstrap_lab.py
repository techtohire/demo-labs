#!/usr/bin/env python3
"""Day-0 OOB Management & SSH bootstrap for Cisco IOSv + Arista cEOS + Auto-Ctrl.

Configures ONLY out-of-band management IP and SSH credentials on each network device
so that Netmiko (scripts/netmiko_automation.py) can take over 100% over SSH.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/bootstrap_lab.py
"""
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-netmiko-multivendor-ospf-bgp-drift")
SSH_USER = os.environ.get("LAB_SSH_USER", "netadmin")
SSH_PASS = os.environ.get("LAB_SSH_PASS", "NetmikoLab2026!")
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


def bootstrap_ceos(name: str, cid: str, mgmt_ip: str):
    print(f"[+] Bootstrapping Day-0 OOB SSH on Arista {name} ({mgmt_ip}/24)...")
    # Configure Linux OOB eth0 directly (cEOS with INTFTYPE=eth exposes adapter 0 as kernel eth0, eth1..24 as Et1..24)
    dexec(cid, f"ip addr flush dev eth0 && ip addr add {mgmt_ip}/24 dev eth0 && ip link set eth0 up")
    cmds = f"""enable
configure terminal
hostname {name}
username {SSH_USER} privilege 15 role network-admin secret {SSH_PASS}
aaa authorization exec default local
management ssh
   no shutdown
exit
end
write memory
"""
    res = subprocess.run(["docker", "exec", "-i", cid, "Cli", "-p", "15"], input=cmds, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"cEOS bootstrap failed on {name}: {res.stderr}")
    print(f"    [OK] {name} eth0(Ma1)={mgmt_ip}/24 SSH enabled")


def strip_iac(data: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(data):
        if data[i] == 255 and i + 2 < len(data):
            i += 3
        else:
            out.append(data[i])
            i += 1
    return out.decode("utf-8", errors="replace")


def bootstrap_iosv(name: str, console_port: int, mgmt_ip: str, timeout_s: int = 180):
    print(f"[+] Waiting for Cisco IOSv {name} console (tcp/{console_port}) to reach CLI prompt...", flush=True)
    deadline = time.time() + timeout_s
    sock = socket.create_connection(("127.0.0.1", console_port), timeout=10)
    sock.settimeout(0.6)

    def read_avail(wait: float = 0.8) -> str:
        end_t = time.time() + wait
        chunks = []
        while time.time() < end_t:
            try:
                chunk = sock.recv(8192)
                if not chunk:
                    break
                chunks.append(chunk)
            except socket.timeout:
                pass
        return strip_iac(b"".join(chunks))

    def send(line: str, wait: float = 0.8) -> str:
        sock.sendall((line + "\r\n").encode("ascii"))
        return read_avail(wait)

    try:
        ready = False
        while time.time() < deadline:
            txt = send("", 1.8)
            low = txt.lower()
            if "initial configuration dialog" in low:
                send("no", 3.0)
                continue
            if "terminate autoinstall" in low:
                send("yes", 3.0)
                continue
            if "press return to get started" in low:
                send("", 2.0)
                continue
            if any(line.rstrip().endswith((">", "#")) for line in txt.splitlines() if line.strip()):
                ready = True
                break
        if not ready:
            raise RuntimeError(f"{name} did not reach IOS prompt within {timeout_s}s")

        print(f"[+] Applying Day-0 OOB SSH config on {name} ({mgmt_ip}/24)...", flush=True)
        send("enable", 0.8)
        send("terminal length 0", 0.6)
        send("configure terminal", 0.8)
        day0_lines = [
            f"hostname {name}",
            "ip domain-name lab.example.internal",
            f"username {SSH_USER} privilege 15 secret {SSH_PASS}",
            "interface GigabitEthernet0/0",
            " description OOB-MANAGEMENT",
            f" ip address {mgmt_ip} 255.255.255.0",
            " no shutdown",
            "exit",
            "crypto key generate rsa modulus 2048",
        ]
        for line in day0_lines:
            out = send(line, 4.0 if "crypto key" in line else 0.7)
            if "replace them" in out.lower():
                send("yes", 4.0)
        for line in [
            "ip ssh version 2",
            "line vty 0 4",
            " login local",
            " transport input ssh",
            "exit",
            "end",
            "write memory",
        ]:
            send(line, 2.5 if "write memory" in line else 0.6)
        print(f"    [OK] {name} Gi0/0={mgmt_ip}/24 SSHv2 enabled", flush=True)
    finally:
        sock.close()


def setup_controller(cid: str):
    print("[+] Preparing Auto-Ctrl (10.99.0.10/24) with Netmiko + inventory + scripts...")
    dexec(cid, "ip addr flush dev eth0 && ip addr add 10.99.0.10/24 dev eth0 && ip link set eth0 up")
    has_netmiko = dexec(cid, "python3 -c 'import netmiko, ntc_templates, jinja2, yaml'", check=False).returncode == 0
    if not has_netmiko:
        dexec(cid, "ip link set eth1 up && udhcpc -i eth1 -q -n -t 8")
        dexec(cid, "apk update >/dev/null && apk add --no-cache py3-pip py3-cryptography py3-bcrypt py3-pynacl py3-yaml py3-jinja2 openssh-client gcc musl-dev python3-dev libffi-dev >/dev/null")
        dexec(cid, "pip3 install --no-cache-dir 'paramiko<4' netmiko ntc-templates >/dev/null")
    dexec(cid, "mkdir -p /opt/netmiko-lab/configs/templates /opt/netmiko-lab/scripts /opt/netmiko-lab/backups")
    dwrite(cid, ROOT / "configs" / "inventory.yaml", "/opt/netmiko-lab/configs/inventory.yaml")
    dwrite(cid, ROOT / "configs" / "templates" / "cisco_ios.j2", "/opt/netmiko-lab/configs/templates/cisco_ios.j2")
    dwrite(cid, ROOT / "configs" / "templates" / "arista_eos.j2", "/opt/netmiko-lab/configs/templates/arista_eos.j2")
    dwrite(cid, ROOT / "scripts" / "netmiko_automation.py", "/opt/netmiko-lab/scripts/netmiko_automation.py")
    dexec(cid, "chmod +x /opt/netmiko-lab/scripts/netmiko_automation.py")
    print("    [OK] Auto-Ctrl ready at /opt/netmiko-lab")


def main():
    pid, nodes = get_nodes()
    print(f"[+] Bootstrapping project {PROJECT_NAME} ({pid})")

    setup_controller(nodes["Auto-Ctrl"]["properties"]["container_id"])
    bootstrap_ceos("CEOS-S1", nodes["CEOS-S1"]["properties"]["container_id"], "10.99.0.21")
    bootstrap_ceos("CEOS-S2", nodes["CEOS-S2"]["properties"]["container_id"], "10.99.0.22")
    bootstrap_iosv("IOS-R1",  nodes["IOS-R1"]["console"], "10.99.0.11")
    bootstrap_iosv("IOS-R2",  nodes["IOS-R2"]["console"], "10.99.0.12")

    print("\n[OK] All 4 multi-vendor routers bootstrapped with OOB SSH. Ready for Netmiko!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
