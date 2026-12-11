#!/usr/bin/env python3
"""Build a 3-zone Palo Alto PA-VM 11.0.2 lab in GNS3 (8192 MB RAM + VM-Series Bootstrap ISO):
  - Mgmt-Cloud (br-labmgmt, 192.0.2.1/25) -> fw-edge-01 mgmt (192.0.2.50/25)
  - untrust (ethernet1/1, 203.0.113.1/24) -> ext-client-01 (203.0.113.10/24)
  - dmz     (ethernet1/2, 198.51.100.1/24) -> dmz-web-01   (198.51.100.20/24)
  - trust   (ethernet1/3, 192.0.2.129/25) -> corp-desktop-01 (192.0.2.140/25)

All subnets are RFC 5737 documentation space inside the local lab VM only.
"""
from __future__ import annotations

import base64
import configparser
import json
import os
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

GNS3_API = "http://127.0.0.1:3080/v2"
PROJECT_NAME = "panos-terraform-lab-v2"
BRIDGE_NAME = "br-labmgmt"
PA_MGMT_IP = "192.0.2.50"
PA_MGMT_MASK = "255.255.255.128"
PA_MGMT_GW = "192.0.2.1"
PA_USER = "admin"
PA_PASS = os.environ.get("PANOS_LAB_PASS", "LabPanos!2026")
PA_IMAGE = "PA-VM-KVM-11.0.2.qcow2"
DOCKER_IMAGE = "panos-lab-host:1.0"
BOOTSTRAP_ISO = os.path.expanduser("~/panos-lab/panos-bootstrap.iso")


def _gns3_auth_header() -> dict[str, str]:
    conf = os.path.expanduser("~/.config/GNS3/2.2/gns3_server.conf")
    if not os.path.exists(conf):
        return {}
    cp = configparser.ConfigParser()
    cp.read(conf)
    if cp.getboolean("Server", "auth", fallback=False):
        user = cp.get("Server", "user", fallback="admin").strip()
        pwd = cp.get("Server", "password", fallback="").strip()
        tok = base64.b64encode(f"{user}:{pwd}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {tok}"}
    return {}


GNS3_AUTH = _gns3_auth_header()


def api(method: str, path: str, body: dict | None = None) -> dict | list:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = dict(GNS3_AUTH)
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        f"{GNS3_API}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"GNS3 API {method} {path} -> HTTP {e.code}: {detail}") from e


def ensure_bridge() -> None:
    rc = subprocess.run(["ip", "link", "show", BRIDGE_NAME], capture_output=True).returncode
    if rc != 0:
        subprocess.run(["sudo", "ip", "link", "add", BRIDGE_NAME, "type", "bridge"], check=True)
    subprocess.run(["sudo", "ip", "addr", "flush", "dev", BRIDGE_NAME], check=False)
    subprocess.run(["sudo", "ip", "addr", "add", "192.0.2.1/25", "dev", BRIDGE_NAME], check=True)
    subprocess.run(["sudo", "ip", "link", "set", BRIDGE_NAME, "up"], check=True)
    print(f"Management bridge ready: {BRIDGE_NAME} = 192.0.2.1/25", flush=True)


def build_bootstrap_iso() -> str:
    bdir = os.path.expanduser("~/panos-lab/bootstrap-src")
    for sub in ("config", "content", "license", "software"):
        os.makedirs(os.path.join(bdir, sub), exist_ok=True)
    init_cfg = (
        "type=static\n"
        f"ip-address={PA_MGMT_IP}\n"
        f"default-gateway={PA_MGMT_GW}\n"
        f"netmask={PA_MGMT_MASK}\n"
        "hostname=fw-edge-01\n"
    )
    with open(os.path.join(bdir, "config", "init-cfg.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(init_cfg)

    tool = "genisoimage" if subprocess.run(["which", "genisoimage"], capture_output=True).returncode == 0 else "mkisofs"
    subprocess.run(
        [
            tool,
            "-J", "-R", "-V", "Bootstrap", "-A", "Bootstrap",
            "-ldots", "-l", "-allow-lowercase", "-allow-multidot",
            "-o", BOOTSTRAP_ISO,
            bdir,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Built VM-Series bootstrap ISO: {BOOTSTRAP_ISO}", flush=True)
    return BOOTSTRAP_ISO


def add_link(pid: str, n1: str, a1: int, p1: int, n2: str, a2: int, p2: int) -> None:
    api(
        "POST",
        f"/projects/{pid}/links",
        {
            "nodes": [
                {"node_id": n1, "adapter_number": a1, "port_number": p1},
                {"node_id": n2, "adapter_number": a2, "port_number": p2},
            ]
        },
    )


def add_drawing(pid: str, text: str, x: int, y: int, color: str = "#1f2937", size: int = 12, bold: bool = True) -> None:
    weight = "bold" if bold else "normal"
    svg = (
        f'<svg width="260" height="32">'
        f'<text font-family="DejaVu Sans" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" fill-opacity="1.0">{text}</text></svg>'
    )
    api("POST", f"/projects/{pid}/drawings", {"svg": svg, "x": x, "y": y, "z": 2})


def add_zone_box(pid: str, x: int, y: int, w: int, h: int, fill: str, stroke: str) -> None:
    svg = (
        f'<svg width="{w}" height="{h}">'
        f'<rect width="{w}" height="{h}" rx="10" ry="10" '
        f'fill="{fill}" fill-opacity="0.45" stroke="{stroke}" stroke-width="2"/></svg>'
    )
    api("POST", f"/projects/{pid}/drawings", {"svg": svg, "x": x, "y": y, "z": 0})


def configure_docker_host(container_id: str, ip_cidr: str, gw: str, role: str, start_web: bool) -> None:
    for _ in range(20):
        r = subprocess.run(["docker", "exec", container_id, "ip", "link", "show", "eth0"], capture_output=True)
        if r.returncode == 0:
            break
        time.sleep(0.5)
    cmds = [
        "ip addr flush dev eth0 || true",
        f"ip addr add {ip_cidr} dev eth0",
        "ip link set eth0 up",
        f"ip route replace default via {gw}",
    ]
    if start_web:
        ip_only = ip_cidr.split("/")[0]
        cmds.append(f"nohup python3 /usr/local/bin/lab_web.py {role} {ip_only} >/tmp/web.log 2>&1 &")
    subprocess.run(["docker", "exec", container_id, "sh", "-c", "; ".join(cmds)], check=True)
    print(f"Configured container {role} ({container_id[:12]}): {ip_cidr} gw {gw} web={start_web}", flush=True)


def _drain(sock: socket.socket, wait: float = 1.5) -> str:
    sock.settimeout(0.25)
    end = time.monotonic() + wait
    buf = bytearray()
    while time.monotonic() < end:
        try:
            chunk = sock.recv(4096)
            if chunk:
                buf.extend(chunk)
        except socket.timeout:
            pass
    return buf.decode("latin-1", errors="ignore")


def wait_and_bootstrap(console_port: int) -> str:
    print(f"Monitoring PA-VM 11.0.2 boot (8192 MB RAM + Bootstrap ISO) on console {console_port}...", flush=True)
    print("Waiting patiently for PA-VM to reach fw-edge-01 login AND HTTPS 192.0.2.50...", flush=True)

    ctx = ssl._create_unverified_context()
    deadline = time.monotonic() + 720
    https_up = False

    # First wait until 192.0.2.50 responds to HTTPS (meaning init-cfg.txt + mgmtsrvr are UP!)
    start_t = time.monotonic()
    while time.monotonic() < deadline:
        elapsed = int(time.monotonic() - start_t)
        try:
            req = urllib.request.Request(f"https://{PA_MGMT_IP}/php/login.php")
            with urllib.request.urlopen(req, context=ctx, timeout=4) as r:
                if r.status == 200:
                    print(f"  [{elapsed}s] HTTPS Web GUI is UP at https://{PA_MGMT_IP}/!", flush=True)
                    https_up = True
                    break
        except Exception:
            pass
        if elapsed % 30 == 0:
            ping_rc = subprocess.run(["ping", "-c", "1", "-W", "1", PA_MGMT_IP], capture_output=True).returncode
            print(f"  [{elapsed}s] ping {PA_MGMT_IP}={'OK' if ping_rc == 0 else 'waiting'} | https=waiting...", flush=True)
        time.sleep(5)

    if not https_up:
        print("WARNING: HTTPS did not come up in 12 min; checking console directly...", flush=True)

    # Now log into console cleanly (using single \n) and change default password if prompted
    sock = socket.create_connection(("127.0.0.1", console_port), timeout=15)
    try:
        _drain(sock, 1.0)
        logged_in = False
        for attempt in range(15):
            sock.sendall(b"\n")
            out = _drain(sock, 2.5)
            print(f"  [console attempt {attempt+1}] {out.strip()[-140:]!r}", flush=True)
            if "admin@fw-edge-01>" in out or "admin@PA-VM>" in out:
                logged_in = True
                break
            if "login:" in out:
                sock.sendall(b"admin\n")
                o1 = _drain(sock, 2.5)
                if "Password:" in o1 or "password:" in o1:
                    pwd = "admin" if attempt % 2 == 0 else PA_PASS
                    sock.sendall((pwd + "\n").encode("ascii"))
                    o2 = _drain(sock, 6.0)
                    print(f"    after pass: {o2.strip()[-200:]!r}", flush=True)
                    if "old password" in o2.lower():
                        print("    First-boot password change prompt! Setting lab password...", flush=True)
                        sock.sendall(b"admin\n")
                        _drain(sock, 2.5)
                        sock.sendall((PA_PASS + "\n").encode("ascii"))
                        _drain(sock, 2.5)
                        sock.sendall((PA_PASS + "\n").encode("ascii"))
                        o3 = _drain(sock, 8.0)
                        print(f"    after confirm: {o3.strip()[-200:]!r}", flush=True)
                        if ">" in o3:
                            logged_in = True
                            break
                    elif ">" in o2:
                        logged_in = True
                        break
            time.sleep(8)

        if logged_in:
            sock.sendall(b"set cli pager off\n")
            _drain(sock, 1.5)
            sock.sendall(b"show system info | match sw-version|model|hostname|ip-address\n")
            print(_drain(sock, 3.0), flush=True)
            sock.sendall(b"show interface hardware\n")
            print(_drain(sock, 3.0), flush=True)
    finally:
        sock.close()

    # Fetch XML API key
    for pwd in (PA_PASS, "admin"):
        qs = urllib.parse.urlencode({"type": "keygen", "user": PA_USER, "password": pwd})
        url = f"https://{PA_MGMT_IP}/api/?{qs}"
        for i in range(15):
            try:
                with urllib.request.urlopen(url, context=ctx, timeout=10) as resp:
                    xml_txt = resp.read().decode("utf-8")
                root = ET.fromstring(xml_txt)
                key = root.findtext(".//key")
                if key:
                    print(f"PAN-OS XML API keygen OK! (https://{PA_MGMT_IP}/api/)", flush=True)
                    env_path = os.path.expanduser("~/panos-lab/.panos_env")
                    with open(env_path, "w", encoding="utf-8") as f:
                        f.write(f"export PANOS_HOSTNAME={PA_MGMT_IP}\n")
                        f.write(f"export PANOS_USERNAME={PA_USER}\n")
                        f.write(f"export PANOS_PASSWORD='{pwd}'\n")
                        f.write(f"export PANOS_API_KEY='{key}'\n")
                        f.write(f"export TF_VAR_panos_hostname={PA_MGMT_IP}\n")
                        f.write(f"export TF_VAR_panos_api_key='{key}'\n")
                    os.chmod(env_path, 0o600)
                    return key
            except Exception as e:
                if i % 5 == 0:
                    print(f"  keygen retry ({e})...", flush=True)
            time.sleep(4)
    raise RuntimeError("Could not obtain PAN-OS XML API key")


def main() -> None:
    ensure_bridge()
    iso_path = build_bootstrap_iso()

    # Stop any running nodes in existing projects without deleting anything
    for p in api("GET", "/projects"):
        if p.get("status") == "opened":
            print(f"Stopping running nodes in existing project {p['name']}...", flush=True)
            try:
                api("POST", f"/projects/{p['project_id']}/nodes/stop")
                api("POST", f"/projects/{p['project_id']}/close")
            except Exception:
                pass
    time.sleep(3)

    proj = api("POST", "/projects", {"name": PROJECT_NAME, "scene_width": 1600, "scene_height": 900})
    pid = proj["project_id"]
    print(f"Created GNS3 project {PROJECT_NAME}: {pid}", flush=True)

    # Zone backdrop boxes
    add_zone_box(pid, -540, -140, 320, 260, "#fee2e2", "#dc2626")
    add_drawing(pid, "UNTRUST ZONE (203.0.113.0/24)", -525, -130, "#991b1b", 11)

    add_zone_box(pid, -160, 140, 320, 210, "#fef3c7", "#d97706")
    add_drawing(pid, "DMZ ZONE (198.51.100.0/24)", -140, 150, "#92400e", 11)

    add_zone_box(pid, 220, -140, 320, 260, "#dcfce7", "#16a34a")
    add_drawing(pid, "TRUST ZONE (192.0.2.128/25)", 235, -130, "#166534", 11)

    add_zone_box(pid, -160, -340, 320, 140, "#dbeafe", "#2563eb")
    add_drawing(pid, "OOB MGMT (192.0.2.0/25)", -120, -330, "#1e40af", 11)

    cloud = api(
        "POST",
        f"/projects/{pid}/nodes",
        {
            "name": "Mgmt-Cloud",
            "node_type": "cloud",
            "compute_id": "local",
            "x": -35,
            "y": -290,
            "symbol": ":/symbols/classic/cloud.svg",
            "properties": {
                "interfaces": [{"name": BRIDGE_NAME, "special": False, "type": "ethernet"}],
                "ports_mapping": [
                    {"interface": BRIDGE_NAME, "name": BRIDGE_NAME, "port_number": 0, "type": "ethernet"}
                ],
            },
        },
    )

    fw = api(
        "POST",
        f"/projects/{pid}/nodes",
        {
            "name": "fw-edge-01",
            "node_type": "qemu",
            "compute_id": "local",
            "x": -35,
            "y": -40,
            "symbol": ":/symbols/classic/firewall.svg",
            "properties": {
                "qemu_path": "/usr/bin/qemu-system-x86_64",
                "hda_disk_image": PA_IMAGE,
                "hda_disk_interface": "virtio",
                "ram": 8192,
                "cpus": 4,
                "adapters": 4,
                "adapter_type": "virtio-net-pci",
                "mac_address": "0c:aa:11:02:01:00",
                "console_type": "telnet",
                "options": f"-cpu host -cdrom {iso_path}",
                "custom_adapters": [
                    {"adapter_number": 0, "port_name": "mgmt"},
                    {"adapter_number": 1, "port_name": "eth1/1"},
                    {"adapter_number": 2, "port_name": "eth1/2"},
                    {"adapter_number": 3, "port_name": "eth1/3"},
                ],
            },
        },
    )

    ext = api(
        "POST",
        f"/projects/{pid}/nodes",
        {
            "name": "ext-client-01",
            "node_type": "docker",
            "compute_id": "local",
            "x": -410,
            "y": -40,
            "symbol": ":/symbols/classic/computer.svg",
            "properties": {"image": DOCKER_IMAGE, "adapters": 1, "console_type": "telnet"},
        },
    )

    dmz = api(
        "POST",
        f"/projects/{pid}/nodes",
        {
            "name": "dmz-web-01",
            "node_type": "docker",
            "compute_id": "local",
            "x": -35,
            "y": 225,
            "symbol": ":/symbols/classic/server.svg",
            "properties": {"image": DOCKER_IMAGE, "adapters": 1, "console_type": "telnet"},
        },
    )

    corp = api(
        "POST",
        f"/projects/{pid}/nodes",
        {
            "name": "corp-desktop-01",
            "node_type": "docker",
            "compute_id": "local",
            "x": 345,
            "y": -40,
            "symbol": ":/symbols/classic/computer.svg",
            "properties": {"image": DOCKER_IMAGE, "adapters": 1, "console_type": "telnet"},
        },
    )

    add_link(pid, cloud["node_id"], 0, 0, fw["node_id"], 0, 0)
    add_link(pid, ext["node_id"], 0, 0, fw["node_id"], 1, 0)
    add_link(pid, dmz["node_id"], 0, 0, fw["node_id"], 2, 0)
    add_link(pid, corp["node_id"], 0, 0, fw["node_id"], 3, 0)

    print("Starting all GNS3 nodes...", flush=True)
    api("POST", f"/projects/{pid}/nodes/start")
    time.sleep(5)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    configure_docker_host(nodes["ext-client-01"]["properties"]["container_id"], "203.0.113.10/24", "203.0.113.1", "ext-client-01", True)
    configure_docker_host(nodes["dmz-web-01"]["properties"]["container_id"], "198.51.100.20/24", "198.51.100.1", "dmz-web-01", True)
    configure_docker_host(nodes["corp-desktop-01"]["properties"]["container_id"], "192.0.2.140/25", "192.0.2.129", "corp-desktop-01", False)

    meta = {
        "project_id": pid,
        "project_name": PROJECT_NAME,
        "fw_console": nodes["fw-edge-01"]["console"],
        "containers": {
            "ext-client-01": nodes["ext-client-01"]["properties"]["container_id"],
            "dmz-web-01": nodes["dmz-web-01"]["properties"]["container_id"],
            "corp-desktop-01": nodes["corp-desktop-01"]["properties"]["container_id"],
        },
    }
    meta_path = os.path.expanduser("~/panos-lab/gns3_meta.json")
    os.makedirs(os.path.dirname(meta_path), exist_ok=True)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    wait_and_bootstrap(nodes["fw-edge-01"]["console"])
    print("GNS3_PANOS_V2_READY", flush=True)


if __name__ == "__main__":
    main()
