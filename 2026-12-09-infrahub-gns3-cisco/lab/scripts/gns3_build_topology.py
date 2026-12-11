#!/usr/bin/env python3
"""Build a 4-node GNS3 Cisco router/switch lab via the local GNS3 v2 API
and bootstrap RFC 5737 management IPs (192.0.2.0/24) + SSHv2 over console.

Lab-only: runs strictly inside the Ubuntu 24.04 lab VM on 127.0.0.1:3080
and local bridge br-labmgmt (192.0.2.1/24).
"""
from __future__ import annotations

import base64
import concurrent.futures
import configparser
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

GNS3_API = "http://127.0.0.1:3080/v2"
PROJECT_NAME = "infrahub-cisco-campus"
BRIDGE_NAME = "br-labmgmt"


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

DEVICES = [
    {
        "name": "core-rtr-01",
        "kind": "router",
        "image": "cisco-router-lab.qcow2",
        "ram": 512,
        "x": -240,
        "y": 40,
        "symbol": ":/symbols/classic/router.svg",
        "mgmt_ip": "192.0.2.11",
        "mgmt_port": 1,
    },
    {
        "name": "core-rtr-02",
        "kind": "router",
        "image": "cisco-router-lab.qcow2",
        "ram": 512,
        "x": 240,
        "y": 40,
        "symbol": ":/symbols/classic/router.svg",
        "mgmt_ip": "192.0.2.12",
        "mgmt_port": 2,
    },
    {
        "name": "dist-sw-01",
        "kind": "switch",
        "image": "cisco-switch-lab.qcow2",
        "ram": 768,
        "x": -120,
        "y": 220,
        "symbol": ":/symbols/classic/multilayer_switch.svg",
        "mgmt_ip": "192.0.2.21",
        "mgmt_port": 3,
    },
    {
        "name": "access-sw-01",
        "kind": "switch",
        "image": "cisco-switch-lab.qcow2",
        "ram": 768,
        "x": 180,
        "y": 220,
        "symbol": ":/symbols/classic/ethernet_switch.svg",
        "mgmt_ip": "192.0.2.22",
        "mgmt_port": 4,
    },
]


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
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def ensure_bridge() -> None:
    rc = subprocess.run(["ip", "link", "show", BRIDGE_NAME], capture_output=True).returncode
    if rc != 0:
        subprocess.run(["sudo", "ip", "link", "add", BRIDGE_NAME, "type", "bridge"], check=True)
    subprocess.run(["sudo", "ip", "addr", "replace", "192.0.2.1/24", "dev", BRIDGE_NAME], check=True)
    subprocess.run(["sudo", "ip", "link", "set", BRIDGE_NAME, "up"], check=True)
    print(f"Management bridge ready: {BRIDGE_NAME} = 192.0.2.1/24", flush=True)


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


def _drain(sock: socket.socket, wait: float = 0.6) -> str:
    sock.settimeout(0.2)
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


def bootstrap_console(dev: dict, port: int) -> tuple[str, bool, str]:
    name = dev["name"]
    ip = dev["mgmt_ip"]
    is_sw = dev["kind"] == "switch"
    deadline = time.monotonic() + 240

    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        ready = False
        buf = ""
        while time.monotonic() < deadline:
            sock.sendall(b"\r\n")
            chunk = _drain(sock, 2.0)
            buf += chunk
            tail = buf[-1200:]
            if "initial configuration dialog" in tail.lower():
                sock.sendall(b"no\r\n")
                time.sleep(2)
                sock.sendall(b"\r\n")
            elif "press return to get started" in tail.lower():
                sock.sendall(b"\r\n")
            elif any(p in tail for p in ("Router>", "Switch>", f"{name}>", "Router#", "Switch#", f"{name}#")):
                ready = True
                break
        if not ready:
            return (name, False, f"Timed out waiting for IOS prompt on telnet {port}")

        cmds = [
            "enable",
            "configure terminal",
            f"hostname {name}",
            "no ip domain-lookup",
            "ip domain-name lab.internal",
            "username admin privilege 15 secret <lab-password>",
            "interface GigabitEthernet0/0",
        ]
        if is_sw:
            cmds.append("no switchport")
        cmds += [
            f"ip address {ip} 255.255.255.0",
            "description Out-of-band lab management",
            "no shutdown",
            "exit",
            "crypto key generate rsa modulus 2048",
            "ip ssh version 2",
            "line vty 0 4",
            "login local",
            "transport input ssh",
            "exec-timeout 30 0",
            "end",
            "write memory",
        ]
        for c in cmds:
            sock.sendall((c + "\r\n").encode("ascii"))
            wait_t = 12.0 if "crypto key" in c else (4.0 if "write memory" in c else 1.0)
            out = _drain(sock, wait_t)
            if "replace them" in out.lower():
                sock.sendall(b"yes\r\n")
                _drain(sock, 5.0)
        sock.sendall(b"show ip interface brief | include GigabitEthernet0/0\r\n")
        verify = _drain(sock, 2.0)
        return (name, True, verify.strip())
    finally:
        sock.close()


def main() -> None:
    ensure_bridge()

    # Check if project already exists; if so, create a fresh uniquely named project or reuse open
    projects = api("GET", "/projects")
    existing = [p for p in projects if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        print(f"Reusing existing GNS3 project {PROJECT_NAME} ({pid})", flush=True)
        api("POST", f"/projects/{pid}/open", {})
        nodes = api("GET", f"/projects/{pid}/nodes")
        node_map = {n["name"]: n for n in nodes}
    else:
        proj = api("POST", "/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created GNS3 project {PROJECT_NAME} ({pid})", flush=True)

        cloud = api(
            "POST",
            f"/projects/{pid}/nodes",
            {
                "name": "Mgmt-Cloud",
                "node_type": "cloud",
                "compute_id": "local",
                "x": 0,
                "y": -260,
                "symbol": ":/symbols/classic/cloud.svg",
                "properties": {
                    "interfaces": [
                        {"name": BRIDGE_NAME, "special": True, "type": "ethernet"}
                    ],
                    "ports_mapping": [
                        {
                            "interface": BRIDGE_NAME,
                            "name": BRIDGE_NAME,
                            "port_number": 0,
                            "type": "ethernet",
                        }
                    ],
                },
            },
        )
        msw = api(
            "POST",
            f"/projects/{pid}/nodes",
            {
                "name": "mgmt-sw",
                "node_type": "ethernet_switch",
                "compute_id": "local",
                "x": 0,
                "y": -130,
                "symbol": ":/symbols/classic/ethernet_switch.svg",
            },
        )
        add_link(pid, cloud["node_id"], 0, 0, msw["node_id"], 0, 0)

        node_map = {}
        for d in DEVICES:
            node = api(
                "POST",
                f"/projects/{pid}/nodes",
                {
                    "name": d["name"],
                    "node_type": "qemu",
                    "compute_id": "local",
                    "x": d["x"],
                    "y": d["y"],
                    "symbol": d["symbol"],
                    "properties": {
                        "hda_disk_image": d["image"],
                        "hda_disk_interface": "virtio",
                        "ram": d["ram"],
                        "cpus": 1,
                        "adapters": 4,
                        "adapter_type": "e1000",
                        "platform": "x86_64",
                        "console_type": "telnet",
                        "qemu_path": "/usr/bin/qemu-system-x86_64",
                        "options": "-nographic",
                    },
                },
            )
            node_map[d["name"]] = node
            # Management link on adapter 0 (Gi0/0)
            add_link(pid, node["node_id"], 0, 0, msw["node_id"], 0, d["mgmt_port"])

        # Data-plane links
        add_link(pid, node_map["core-rtr-01"]["node_id"], 1, 0, node_map["core-rtr-02"]["node_id"], 1, 0)
        add_link(pid, node_map["core-rtr-01"]["node_id"], 2, 0, node_map["dist-sw-01"]["node_id"], 1, 0)
        add_link(pid, node_map["core-rtr-02"]["node_id"], 2, 0, node_map["dist-sw-01"]["node_id"], 2, 0)
        add_link(pid, node_map["dist-sw-01"]["node_id"], 3, 0, node_map["access-sw-01"]["node_id"], 1, 0)
        print("Wired management + data-plane links across 4 Cisco nodes.", flush=True)

    # Start all 4 Cisco nodes
    for d in DEVICES:
        nid = node_map[d["name"]]["node_id"]
        api("POST", f"/projects/{pid}/nodes/{nid}/start", {})
    print("Started all 4 KVM-accelerated Cisco nodes; waiting for IOS boot & bootstrapping SSHv2...", flush=True)

    # Refresh console ports
    nodes = api("GET", f"/projects/{pid}/nodes")
    node_map = {n["name"]: n for n in nodes}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(bootstrap_console, d, node_map[d["name"]]["console"]) for d in DEVICES]
        for f in concurrent.futures.as_completed(futs):
            name, ok, msg = f.result()
            print(f"[{name}] bootstrap_ok={ok}\n{msg}\n", flush=True)
            if not ok:
                sys.exit(1)

    print("Verifying ICMP reachability on 192.0.2.0/24...", flush=True)
    for d in DEVICES:
        rc = subprocess.run(["ping", "-c", "2", "-W", "2", d["mgmt_ip"]], capture_output=True).returncode
        print(f"  ping {d['name']} ({d['mgmt_ip']}): {'OK' if rc == 0 else 'FAIL'}", flush=True)
        if rc != 0:
            sys.exit(1)
    print(f"PROJECT_ID={pid}", flush=True)


if __name__ == "__main__":
    main()
