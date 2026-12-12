#!/usr/bin/env python3
"""Provision the GNS3 Wazuh SIEM + 2 Ubuntu 24.04 Desktop Agents lab via GNS3 v2 API.

Topology (isolated RFC 5737 subnet 192.0.2.0/24):
  - wazuh-siem-01     (192.0.2.10/24 via br-wazuh-soc -> Wazuh 4.14 Manager/Indexer/Dashboard)
  - sw-soc-lan        (GNS3 Ethernet Switch connecting SIEM + both Ubuntu Desktops)
  - ubuntu-desktop-01 (192.0.2.21/24, Ubuntu 24.04 XFCE Desktop GNS3 Docker node)
  - ubuntu-desktop-02 (192.0.2.22/24, Ubuntu 24.04 XFCE Desktop GNS3 Docker node)
"""
from __future__ import annotations

import base64
import configparser
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_NAME = "wazuh-soc-gns3-lab"
TEMPLATE_NAME = "Ubuntu-24.04-Desktop-Agent"
DOCKER_IMAGE = "ubuntu-desktop-wazuh:24.04"
BRIDGE_IF = "br-wazuh-soc"


def _gns3_headers() -> dict[str, str]:
    cp = configparser.ConfigParser()
    cp.read(Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf")
    u = cp["Server"].get("user", "admin")
    p = cp["Server"].get("password", "")
    tok = base64.b64encode(f"{u}:{p}".encode()).decode()
    return {"Authorization": f"Basic {tok}", "Content-Type": "application/json"}


def gns3(method: str, path: str, body: dict | None = None) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:3080{path}", data=data, headers=_gns3_headers(), method=method
    )
    try:
        raw = urllib.request.urlopen(req, timeout=30).read().decode()
        return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GNS3 {method} {path} -> HTTP {e.code}: {e.read().decode()}") from e


def ensure_template() -> str:
    for t in gns3("GET", "/v2/templates"):
        if t.get("name") == TEMPLATE_NAME:
            print(f"  -> Reusing existing GNS3 template: {TEMPLATE_NAME} ({t['template_id']})")
            return t["template_id"]
    payload = {
        "name": TEMPLATE_NAME,
        "template_type": "docker",
        "compute_id": "local",
        "image": DOCKER_IMAGE,
        "adapters": 1,
        "start_command": "/usr/local/bin/start-desktop.sh",
        "console_type": "telnet",
        "console_auto_start": False,
        "symbol": ":/symbols/classic/computer.svg",
        "category": "guest",
    }
    res = gns3("POST", "/v2/templates", payload)
    print(f"  -> Created GNS3 Docker template: {TEMPLATE_NAME} ({res['template_id']})")
    return res["template_id"]


def ensure_project() -> str:
    for p in gns3("GET", "/v2/projects"):
        if p.get("name") == PROJECT_NAME:
            pid = p["project_id"]
            if p.get("status") != "opened":
                gns3("POST", f"/v2/projects/{pid}/open", {})
            print(f"  -> Opened existing GNS3 project: {PROJECT_NAME} ({pid})")
            return pid
    res = gns3("POST", "/v2/projects", {
        "name": PROJECT_NAME,
        "auto_close": False,
        "auto_open": True,
        "auto_start": False,
        "show_interface_labels": True,
        "show_grid": False,
        "scene_width": 1600,
        "scene_height": 900,
    })
    pid = res["project_id"]
    print(f"  -> Created GNS3 project: {PROJECT_NAME} ({pid})")
    return pid


def _add_label(pid: str, text: str, x: int, y: int, color: str = "#1e293b", size: int = 12) -> None:
    svg = (
        f'<svg width="320" height="44">'
        f'<text font-family="DejaVu Sans" font-size="{size}" font-weight="bold" fill="{color}">{text}</text>'
        f'</svg>'
    )
    gns3("POST", f"/v2/projects/{pid}/drawings", {"svg": svg, "x": x, "y": y, "z": 2})


def _docker_cid(substring: str) -> str:
    out = subprocess.check_output(["docker", "ps", "--format", "{{.ID}} {{.Names}}"], text=True)
    for ln in out.splitlines():
        if substring in ln:
            return ln.split(" ", 1)[0]
    raise RuntimeError(f"Container matching '{substring}' not running")


def configure_agent_ips() -> None:
    for host, ip in [("ubuntu-desktop-01", "192.0.2.21"), ("ubuntu-desktop-02", "192.0.2.22")]:
        cid = _docker_cid(host)
        cmd = (
            f"hostname {host}; "
            f"ip addr flush dev eth0; "
            f"ip addr add {ip}/24 dev eth0; "
            f"ip link set eth0 up; "
            f"ip route replace default via 192.0.2.1; "
            f"printf 'nameserver 8.8.8.8\\nnameserver 1.1.1.1\\n' > /etc/resolv.conf; "
            f"echo '192.0.2.10 wazuh-siem-01' >> /etc/hosts; "
            f"echo '192.0.2.21 ubuntu-desktop-01' >> /etc/hosts; "
            f"echo '192.0.2.22 ubuntu-desktop-02' >> /etc/hosts"
        )
        subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True)
        ping = subprocess.run(
            ["docker", "exec", cid, "ping", "-c", "2", "-W", "2", "192.0.2.10"],
            capture_output=True, text=True,
        )
        ok = "0% packet loss" in ping.stdout
        print(f"  -> {host} ({ip}/24) -> ping wazuh-siem-01 (192.0.2.10): {'OK' if ok else 'FAIL'}")


def main() -> None:
    print("[1/4] Registering Ubuntu 24.04 Desktop GNS3 Docker template...")
    tid = ensure_template()

    print("[2/4] Opening/creating GNS3 project with interface labels enabled...")
    pid = ensure_project()
    gns3("PUT", f"/v2/projects/{pid}", {"show_interface_labels": True})

    nodes = {n["name"]: n for n in gns3("GET", f"/v2/projects/{pid}/nodes")}
    if not nodes:
        print("[3/4] Placing wazuh-siem-01, sw-soc-lan, ubuntu-desktop-01, and ubuntu-desktop-02...")
        siem = gns3("POST", f"/v2/projects/{pid}/nodes", {
            "name": "wazuh-siem-01",
            "node_type": "cloud",
            "compute_id": "local",
            "symbol": ":/symbols/classic/server.svg",
            "x": -35, "y": -230,
            "properties": {
                "ports_mapping": [
                    {"interface": BRIDGE_IF, "name": BRIDGE_IF, "port_number": 0, "type": "ethernet"}
                ]
            },
        })
        sw = gns3("POST", f"/v2/projects/{pid}/nodes", {
            "name": "sw-soc-lan",
            "node_type": "ethernet_switch",
            "compute_id": "local",
            "symbol": ":/symbols/classic/ethernet_switch.svg",
            "x": -35, "y": -20,
        })
        u1 = gns3("POST", f"/v2/projects/{pid}/templates/{tid}", {
            "name": "ubuntu-desktop-01", "x": -270, "y": 165,
        })
        u2 = gns3("POST", f"/v2/projects/{pid}/templates/{tid}", {
            "name": "ubuntu-desktop-02", "x": 200, "y": 165,
        })

        # Wire all nodes cleanly to sw-soc-lan
        gns3("POST", f"/v2/projects/{pid}/links", {"nodes": [
            {"node_id": siem["node_id"], "adapter_number": 0, "port_number": 0},
            {"node_id": sw["node_id"], "adapter_number": 0, "port_number": 0},
        ]})
        gns3("POST", f"/v2/projects/{pid}/links", {"nodes": [
            {"node_id": u1["node_id"], "adapter_number": 0, "port_number": 0},
            {"node_id": sw["node_id"], "adapter_number": 0, "port_number": 1},
        ]})
        gns3("POST", f"/v2/projects/{pid}/links", {"nodes": [
            {"node_id": u2["node_id"], "adapter_number": 0, "port_number": 0},
            {"node_id": sw["node_id"], "adapter_number": 0, "port_number": 2},
        ]})

        _add_label(pid, "Wazuh 4.14 SIEM (192.0.2.10/24 | Ports 1514, 1515, 443)", -185, -275, "#1d4ed8", 12)
        _add_label(pid, "RFC 5737 Isolated SOC LAN: 192.0.2.0/24", 55, -28, "#475569", 11)
        _add_label(pid, "192.0.2.21/24 (SSH + FIM Target)", -345, 245, "#047857", 11)
        _add_label(pid, "192.0.2.22/24 (Sudo + User + Custom Rule)", 125, 245, "#b45309", 11)
        nodes = {n["name"]: n for n in gns3("GET", f"/v2/projects/{pid}/nodes")}

    print("[4/4] Starting all GNS3 nodes and configuring RFC 5737 IPs...")
    gns3("POST", f"/v2/projects/{pid}/nodes/start", {})
    time.sleep(5)
    configure_agent_ips()
    print(f"GNS3_LAB_READY project_id={pid}")


if __name__ == "__main__":
    main()
