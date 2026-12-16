#!/usr/bin/env python3
"""
Idempotent GNS3 v2 REST API topology builder for the Robot Framework + Scrapli
+ Qwen AI network assurance gate lab on REAL GNS3 devices.

Creates (or updates) project `robot-scrapli-qwen-assurance` with 8 real nodes:
  - nat0     (GNS3 built-in NAT -> virbr0 192.168.122.0/24)
  - ci       (Ubuntu 24.04 Cloud, 2 vCPU, 2048 MB, 12G, eth0=NAT, eth1=10.20.0.50/24)
  - ovs-br1  (gns3/openvswitch:latest Docker appliance, 8 adapters, L2 br0)
  - vyos-r1  (VyOS rolling nightly 2026.12.15-0019-rolling, 2 vCPU, 1280 MB, 2 NICs)
  - frr-core (Ubuntu 24.04 + FRR, 1 vCPU, 768 MB, 2 NICs)
  - vyos-r2  (VyOS rolling nightly 2026.12.15-0019-rolling, 1 vCPU, 1280 MB, 2 NICs)
  - far-sw1  (GNS3 built-in Ethernet switch, 0 RAM, carrier for 198.51.100.0/24)
  - client1  (Ubuntu 24.04 Cloud host, 1 vCPU, 768 MB, 1 NIC)

Total QEMU RAM: 6144 MB (6.0 GiB).
Reads GNS3 credentials dynamically from ~/.config/GNS3/2.2/gns3_server.conf
(never logs or prints passwords or .env values).
"""

from __future__ import annotations

import argparse
import configparser
import json
import os
import re
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import requests

PROJECT_NAME = "robot-scrapli-qwen-assurance"
VYOS_TAG = "2026.12.15-0019-rolling"
VYOS_IMAGE = f"vyos-rolling-{VYOS_TAG}.qcow2"
CI_IMAGE = "ubuntu-24.04-ci-20261213.qcow2"
FRR_IMAGE = "ubuntu-24.04-frr-20261213.qcow2"
HOST_IMAGE = "ubuntu-24.04-host-20261213.qcow2"
OVS_IMAGE = "gns3/openvswitch:latest"
QEMU_BINARY = "/usr/bin/qemu-system-x86_64"
LAB_PASSWORD = os.environ.get("LAB_DEVICE_PASSWORD", "ChangeMe-Lab-Passw0rd")

SCRIPT_DIR = Path(__file__).resolve().parent
GNS3_QEMU_DIR = Path.home() / "GNS3" / "images" / "QEMU"
LAB_DIR = Path.home() / "rf-lab"

CI_BASE_MAC = "0c:42:00:00:30:00"
VYOS_R1_BASE_MAC = "0c:42:00:00:31:00"
FRR_CORE_BASE_MAC = "0c:42:00:00:32:00"
VYOS_R2_BASE_MAC = "0c:42:00:00:33:00"
CLIENT1_BASE_MAC = "0c:42:00:00:34:00"


def load_gns3_auth() -> tuple[str, tuple[str, str]]:
    cfg = configparser.ConfigParser()
    conf_path = Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf"
    if not conf_path.is_file():
        raise FileNotFoundError(f"GNS3 server config not found: {conf_path}")
    cfg.read(conf_path)
    host = cfg.get("Server", "host", fallback="127.0.0.1")
    if host == "localhost":
        host = "127.0.0.1"
    port = cfg.get("Server", "port", fallback="3080")
    user = cfg.get("Server", "user", fallback="admin")
    pw = cfg.get("Server", "password", fallback="")
    return f"http://{host}:{port}/v2", (user, pw)


def ensure_gns3_running(base_url: str, auth: tuple[str, str]) -> dict[str, Any]:
    try:
        r = requests.get(f"{base_url}/version", auth=auth, timeout=5)
        if r.status_code == 200:
            return r.json()
    except requests.RequestException:
        pass

    print("Starting gns3server daemon...")
    log_path = Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.log"
    subprocess.Popen(
        ["gns3server", "--daemon", "--log", str(log_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(25):
        time.sleep(1)
        try:
            r = requests.get(f"{base_url}/version", auth=auth, timeout=5)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            continue
    raise RuntimeError("gns3server did not come up on configured API endpoint")


def read_demo_ssh_pubkey() -> str:
    pub_path = Path.home() / ".ssh" / "id_ed25519.pub"
    if not pub_path.is_file():
        priv_path = pub_path.with_suffix("")
        priv_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(priv_path), "-C", "demo@demo-lab"],
            check=True,
        )
    return pub_path.read_text(encoding="utf-8").strip()


def build_cloud_init_seeds(cloud_init_dir: Path, pubkey: str) -> None:
    GNS3_QEMU_DIR.mkdir(parents=True, exist_ok=True)
    for node in ("ci", "frr-core", "client1"):
        src_dir = cloud_init_dir / node
        user_data = (src_dir / "user-data").read_text(encoding="utf-8").replace(
            "REPLACE_WITH_DEMO_LAB_SSH_PUBKEY", pubkey
        )
        meta_data = (src_dir / "meta-data").read_text(encoding="utf-8")
        net_cfg = (src_dir / "network-config").read_text(encoding="utf-8")
        out_iso = GNS3_QEMU_DIR / f"rf-{node}-seed.iso"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            ud = tmp_p / "user-data"
            md = tmp_p / "meta-data"
            nc = tmp_p / "network-config"
            ud.write_text(user_data, encoding="utf-8", newline="\n")
            md.write_text(meta_data, encoding="utf-8", newline="\n")
            nc.write_text(net_cfg, encoding="utf-8", newline="\n")
            subprocess.run(
                ["cloud-localds", "-N", str(nc), str(out_iso), str(ud), str(md)],
                check=True,
            )
        print(f"Built cloud-init seed ISO: {out_iso}")


class Gns3Client:
    def __init__(self, base_url: str, auth: tuple[str, str]):
        self.base_url = base_url
        self.s = requests.Session()
        self.s.auth = auth

    def req(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        r = self.s.request(method, url, timeout=kwargs.pop("timeout", 60), **kwargs)
        if not r.ok:
            raise RuntimeError(f"GNS3 API {method} {path} failed ({r.status_code}): {r.text}")
        if r.text.strip():
            return r.json()
        return None


def get_or_create_project(api: Gns3Client, recreate: bool) -> dict[str, Any]:
    projects = api.req("GET", "/projects")
    existing = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if existing and recreate:
        print(f"Recreating existing GNS3 project {PROJECT_NAME} ({existing['project_id']})...")
        try:
            api.req("POST", f"/projects/{existing['project_id']}/nodes/stop")
        except Exception:
            pass
        try:
            api.req("POST", f"/projects/{existing['project_id']}/close")
        except Exception:
            pass
        api.req("DELETE", f"/projects/{existing['project_id']}")
        existing = None

    if existing:
        if existing.get("status") != "opened":
            existing = api.req("POST", f"/projects/{existing['project_id']}/open")
        print(f"Using existing GNS3 project {PROJECT_NAME} ({existing['project_id']})")
        return existing

    proj = api.req("POST", "/projects", json={"name": PROJECT_NAME, "auto_close": False})
    print(f"Created GNS3 project {PROJECT_NAME} ({proj['project_id']})")
    return proj


def ensure_node(
    api: Gns3Client,
    pid: str,
    existing_by_name: dict[str, dict[str, Any]],
    spec: dict[str, Any],
) -> dict[str, Any]:
    name = spec["name"]
    if name in existing_by_name:
        print(f"  Node exists: {name} ({existing_by_name[name]['node_id']})")
        return existing_by_name[name]
    node = api.req("POST", f"/projects/{pid}/nodes", json=spec)
    print(f"  Created node: {name} ({node['node_id']}) console={node.get('console')}")
    return node


def ensure_link(
    api: Gns3Client,
    pid: str,
    existing_links: list[dict[str, Any]],
    n1: dict[str, Any],
    a1: int,
    p1: int,
    n2: dict[str, Any],
    a2: int,
    p2: int,
) -> None:
    target = {
        (n1["node_id"], a1, p1),
        (n2["node_id"], a2, p2),
    }
    for link in existing_links:
        pts = {(ep["node_id"], ep["adapter_number"], ep["port_number"]) for ep in link["nodes"]}
        if pts == target:
            return
    payload = {
        "nodes": [
            {"node_id": n1["node_id"], "adapter_number": a1, "port_number": p1},
            {"node_id": n2["node_id"], "adapter_number": a2, "port_number": p2},
        ]
    }
    api.req("POST", f"/projects/{pid}/links", json=payload)
    print(f"  Linked {n1['name']}[a{a1}/p{p1}] <-> {n2['name']}[a{a2}/p{p2}]")


class TelnetSerial:
    """Minimal raw TCP client for GNS3 QEMU serial console ports."""

    def __init__(self, host: str, port: int, timeout: float = 10.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(0.5)
        self.buf = ""

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _drain(self) -> str:
        chunks = []
        while True:
            try:
                data = self.sock.recv(4096)
                if not data:
                    break
                cleaned = bytearray()
                i = 0
                while i < len(data):
                    if data[i] == 0xFF and i + 2 < len(data) and data[i + 1] in (0xFB, 0xFC, 0xFD, 0xFE):
                        i += 3
                    elif data[i] == 0xFF and i + 1 < len(data):
                        i += 2
                    else:
                        cleaned.append(data[i])
                        i += 1
                chunks.append(cleaned.decode("utf-8", errors="ignore"))
            except socket.timeout:
                break
        text = "".join(chunks)
        self.buf += text
        return text

    def send(self, s: str) -> None:
        self.sock.sendall(s.encode("utf-8"))

    def expect(self, pattern: str, timeout: float = 60.0, nudge: bool = False) -> str:
        rx = re.compile(pattern, re.MULTILINE)
        deadline = time.time() + timeout
        last_nudge = 0.0
        while time.time() < deadline:
            self._drain()
            m = rx.search(self.buf)
            if m:
                out = self.buf[: m.end()]
                self.buf = self.buf[m.end() :]
                return out
            if nudge and time.time() - last_nudge > 4.0:
                self.send("\r")
                last_nudge = time.time()
            time.sleep(0.2)
        raise TimeoutError(f"Timeout waiting for /{pattern}/; tail={self.buf[-300:]!r}")


def bootstrap_vyos_console(
    name: str,
    console_port: int,
    interfaces: list[tuple[str, str, str]],
    loopback_cidr: str,
    pubkey: str,
    extra_cmds: list[str] | None = None,
) -> None:
    print(f"Bootstrapping {name} via serial console 127.0.0.1:{console_port}...")
    ts = TelnetSerial("127.0.0.1", console_port)
    try:
        out = ts.expect(r"(login:|vyos@[\w-]+:~\$|vyos@[\w-]+#)", timeout=210, nudge=True)
        if "login:" in out[-40:]:
            ts.send("vyos\r")
            ts.expect(r"Password:", timeout=20)
            ts.send(f"{LAB_PASSWORD}\r")
            ts.expect(r"vyos@[\w-]+:~\$", timeout=30)
        elif out.rstrip().endswith("#"):
            ts.send("exit discard\r")
            ts.expect(r"vyos@[\w-]+:~\$", timeout=20)

        ts.send("configure\r")
        ts.expect(r"vyos@[\w-]+#", timeout=20)

        cmds = [
            f"set system host-name {name}",
            f"set interfaces loopback lo address {loopback_cidr}",
        ]
        for ifname, ip_cidr, desc in interfaces:
            cmds.append(f"set interfaces ethernet {ifname} address {ip_cidr}")
            cmds.append(f"set interfaces ethernet {ifname} description {desc}")

        key_parts = pubkey.split()
        if len(key_parts) >= 2:
            key_type, key_val = key_parts[0], key_parts[1]
            cmds.append(f"set system login user vyos authentication public-keys demo-lab type {key_type}")
            cmds.append(f"set system login user vyos authentication public-keys demo-lab key {key_val}")

        cmds.extend(
            [
                "set service ssh port 22",
                "delete service ssh disable-host-validation",
            ]
        )
        if extra_cmds:
            cmds.extend(extra_cmds)

        for cmd in cmds:
            ts.send(f"{cmd}\r")
            ts.expect(r"vyos@[\w-]+#", timeout=20)

        ts.send("commit\r")
        ts.expect(r"vyos@[\w-]+#", timeout=90)
        ts.send("save\r")
        ts.expect(r"vyos@[\w-]+#", timeout=60)
        ts.send("exit\r")
        ts.expect(r"vyos@[\w-]+:~\$", timeout=20)
        print(f"  {name} bootstrapped with interfaces {interfaces}, lo={loopback_cidr}, and SSH enabled.")
    finally:
        ts.close()


def discover_ci_nat_ip(timeout: int = 240) -> str:
    print(f"Waiting for ci NAT DHCP lease ({CI_BASE_MAC})...")
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = subprocess.run(
            ["virsh", "-c", "qemu:///system", "net-dhcp-leases", "default"],
            capture_output=True,
            text=True,
        )
        for line in res.stdout.splitlines():
            if CI_BASE_MAC in line.lower():
                m = re.search(r"(\d+\.\d+\.\d+\.\d+)/\d+", line)
                if m:
                    ip = m.group(1)
                    print(f"  ci NAT IP discovered: {ip}")
                    return ip
        time.sleep(3)
    raise TimeoutError("Timed out waiting for ci DHCP lease on libvirt default network")


def provision_ci_credentials(ci_ip: str, timeout: int = 180) -> None:
    """Wait for SSH on ci, install the shared lab SSH keypair, and copy .env (chmod 600)."""
    ssh_opts = [
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=5",
        "-o", "LogLevel=ERROR",
    ]
    print(f"Waiting for SSH and cloud-init readiness on ci ({ci_ip})...")
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = subprocess.run(
            ["ssh", *ssh_opts, f"netops@{ci_ip}", "test -d /home/netops/rf-lab && test -d /home/netops/.ssh"],
            capture_output=True,
            text=True,
        )
        if r.returncode == 0:
            break
        time.sleep(3)
    else:
        raise TimeoutError(f"Timed out waiting for SSH/cloud-init readiness on ci ({ci_ip})")

    priv_key = Path.home() / ".ssh" / "id_ed25519"
    pub_key = Path.home() / ".ssh" / "id_ed25519.pub"
    subprocess.run(
        ["scp", *ssh_opts, str(priv_key), str(pub_key), f"netops@{ci_ip}:/home/netops/.ssh/"],
        check=True,
    )
    subprocess.run(
        [
            "ssh", *ssh_opts, f"netops@{ci_ip}",
            "chmod 700 /home/netops/.ssh && chmod 600 /home/netops/.ssh/id_ed25519 && chmod 644 /home/netops/.ssh/id_ed25519.pub",
        ],
        check=True,
    )
    print("  Installed lab SSH keypair onto ci:/home/netops/.ssh/ (mode 600/644)")

    env_path = LAB_DIR / ".env"
    if env_path.is_file():
        subprocess.run(
            ["scp", *ssh_opts, str(env_path), f"netops@{ci_ip}:/home/netops/rf-lab/.env"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            ["ssh", *ssh_opts, f"netops@{ci_ip}", "chmod 600 /home/netops/rf-lab/.env"],
            check=True,
        )
        print("  Copied ~/rf-lab/.env to ci:/home/netops/rf-lab/.env (mode 600, contents redacted)")
    else:
        print("  Note: ~/rf-lab/.env not found on demo-lab; skipping .env copy")


def build_topology(recreate: bool, skip_bootstrap: bool) -> dict[str, Any]:
    base_url, auth = load_gns3_auth()
    ver = ensure_gns3_running(base_url, auth)
    print(f"Connected to GNS3 server {ver.get('version')}")

    for img in (VYOS_IMAGE, CI_IMAGE, FRR_IMAGE, HOST_IMAGE):
        p = GNS3_QEMU_DIR / img
        if not p.is_file():
            raise FileNotFoundError(f"Missing required QEMU base image: {p}")

    pubkey = read_demo_ssh_pubkey()
    cloud_init_dir = SCRIPT_DIR / "cloud-init"
    if not cloud_init_dir.is_dir():
        cloud_init_dir = LAB_DIR / "topology" / "cloud-init"
    build_cloud_init_seeds(cloud_init_dir, pubkey)

    api = Gns3Client(base_url, auth)
    proj = get_or_create_project(api, recreate=recreate)
    pid = proj["project_id"]

    existing_nodes = api.req("GET", f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in existing_nodes}

    node_specs = [
        {
            "name": "nat0",
            "node_type": "nat",
            "compute_id": "local",
            "x": -160,
            "y": -230,
        },
        {
            "name": "ci",
            "node_type": "qemu",
            "compute_id": "local",
            "x": -160,
            "y": -90,
            "console_type": "telnet",
            "properties": {
                "qemu_path": QEMU_BINARY,
                "ram": 2048,
                "cpus": 2,
                "adapters": 2,
                "adapter_type": "virtio-net-pci",
                "mac_address": CI_BASE_MAC,
                "hda_disk_image": CI_IMAGE,
                "hda_disk_interface": "virtio",
                "cdrom_image": "rf-ci-seed.iso",
                "boot_priority": "c",
                "options": "-cpu host",
            },
        },
        {
            "name": "ovs-br1",
            "node_type": "docker",
            "compute_id": "local",
            "x": -160,
            "y": 80,
            "console_type": "telnet",
            "properties": {
                "image": OVS_IMAGE,
                "adapters": 8,
            },
        },
        {
            "name": "client1",
            "node_type": "qemu",
            "compute_id": "local",
            "x": -360,
            "y": 80,
            "console_type": "telnet",
            "properties": {
                "qemu_path": QEMU_BINARY,
                "ram": 768,
                "cpus": 1,
                "adapters": 1,
                "adapter_type": "virtio-net-pci",
                "mac_address": CLIENT1_BASE_MAC,
                "hda_disk_image": HOST_IMAGE,
                "hda_disk_interface": "virtio",
                "cdrom_image": "rf-client1-seed.iso",
                "boot_priority": "c",
                "options": "-cpu host",
            },
        },
        {
            "name": "vyos-r1",
            "node_type": "qemu",
            "compute_id": "local",
            "x": 40,
            "y": 80,
            "console_type": "telnet",
            "properties": {
                "qemu_path": QEMU_BINARY,
                "ram": 1280,
                "cpus": 2,
                "adapters": 2,
                "adapter_type": "virtio-net-pci",
                "mac_address": VYOS_R1_BASE_MAC,
                "hda_disk_image": VYOS_IMAGE,
                "hda_disk_interface": "virtio",
                "boot_priority": "c",
                "options": "-cpu host",
            },
        },
        {
            "name": "frr-core",
            "node_type": "qemu",
            "compute_id": "local",
            "x": 240,
            "y": 80,
            "console_type": "telnet",
            "properties": {
                "qemu_path": QEMU_BINARY,
                "ram": 768,
                "cpus": 1,
                "adapters": 2,
                "adapter_type": "virtio-net-pci",
                "mac_address": FRR_CORE_BASE_MAC,
                "hda_disk_image": FRR_IMAGE,
                "hda_disk_interface": "virtio",
                "cdrom_image": "rf-frr-core-seed.iso",
                "boot_priority": "c",
                "options": "-cpu host",
            },
        },
        {
            "name": "vyos-r2",
            "node_type": "qemu",
            "compute_id": "local",
            "x": 440,
            "y": 80,
            "console_type": "telnet",
            "properties": {
                "qemu_path": QEMU_BINARY,
                "ram": 1280,
                "cpus": 1,
                "adapters": 2,
                "adapter_type": "virtio-net-pci",
                "mac_address": VYOS_R2_BASE_MAC,
                "hda_disk_image": VYOS_IMAGE,
                "hda_disk_interface": "virtio",
                "boot_priority": "c",
                "options": "-cpu host",
            },
        },
        {
            "name": "far-sw1",
            "node_type": "ethernet_switch",
            "compute_id": "local",
            "x": 620,
            "y": 80,
        },
    ]

    nodes = {}
    for spec in node_specs:
        nodes[spec["name"]] = ensure_node(api, pid, by_name, spec)

    existing_links = api.req("GET", f"/projects/{pid}/links")
    links_spec = [
        # CI internet NAT
        ("ci", 0, 0, "nat0", 0, 0),
        # Branch LAN on ovs-br1 (10.20.0.0/24)
        ("vyos-r1", 0, 0, "ovs-br1", 0, 0),   # ovs-br1 eth0 <-> vyos-r1 eth0 (10.20.0.1/24)
        ("client1", 0, 0, "ovs-br1", 1, 0),   # ovs-br1 eth1 <-> client1 eth0 (10.20.0.10/24)
        ("ci", 1, 0, "ovs-br1", 2, 0),        # ovs-br1 eth2 <-> ci eth1 (10.20.0.50/24)
        # Routed core
        ("vyos-r1", 1, 0, "frr-core", 0, 0),  # 10.12.0.0/30 (OSPF Area 0)
        ("frr-core", 1, 0, "vyos-r2", 0, 0),  # 10.23.0.0/30 (eBGP AS 65001 <-> AS 65002)
        # Far-side external LAN carrier
        ("vyos-r2", 1, 0, "far-sw1", 0, 0),   # 198.51.100.1/24 link carrier UP
    ]
    for a_name, a_ad, a_p, b_name, b_ad, b_p in links_spec:
        ensure_link(api, pid, existing_links, nodes[a_name], a_ad, a_p, nodes[b_name], b_ad, b_p)

    print("Starting all nodes in GNS3 project...")
    api.req("POST", f"/projects/{pid}/nodes/start", timeout=180)

    refreshed = {n["name"]: n for n in api.req("GET", f"/projects/{pid}/nodes")}
    for name, n in refreshed.items():
        print(f"  {name:10s} status={n['status']:8s} console={n.get('console')}")

    result: dict[str, Any] = {
        "project_id": pid,
        "nodes": {
            k: {
                "id": v["node_id"],
                "status": v["status"],
                "console": v.get("console"),
                "container_id": v.get("properties", {}).get("container_id"),
            }
            for k, v in refreshed.items()
        },
    }

    if not skip_bootstrap:
        bootstrap_vyos_console(
            "vyos-r1",
            refreshed["vyos-r1"]["console"],
            [
                ("eth0", "10.20.0.1/24", "BRANCH-LAN"),
                ("eth1", "10.12.0.1/30", "TO-FRR-CORE"),
            ],
            "10.255.0.1/32",
            pubkey,
            extra_cmds=[
                "set protocols static route 10.23.0.0/30 next-hop 10.12.0.2 distance 200",
            ],
        )
        bootstrap_vyos_console(
            "vyos-r2",
            refreshed["vyos-r2"]["console"],
            [
                ("eth0", "10.23.0.2/30", "TO-FRR-CORE"),
                ("eth1", "198.51.100.1/24", "FAR-EXTERNAL-LAN"),
            ],
            "10.255.0.3/32",
            pubkey,
            extra_cmds=[
                "set protocols static route 10.20.0.0/24 next-hop 10.23.0.1 distance 200",
            ],
        )
        ci_ip = discover_ci_nat_ip()
        result["ci_nat_ip"] = ci_ip
        LAB_DIR.mkdir(parents=True, exist_ok=True)
        (LAB_DIR / "ci_ip.txt").write_text(f"{ci_ip}\n", encoding="utf-8")
        print(f"Wrote ci NAT IP to {LAB_DIR / 'ci_ip.txt'}")
        provision_ci_credentials(ci_ip)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Build & boot the robot-scrapli-qwen-assurance GNS3 topology.")
    parser.add_argument("--recreate", action="store_true", help="Delete and recreate project if it already exists")
    parser.add_argument("--skip-bootstrap", action="store_true", help="Skip VyOS console bootstrap and ci provisioning")
    args = parser.parse_args()
    res = build_topology(recreate=args.recreate, skip_bootstrap=args.skip_bootstrap)
    print("Topology build complete:")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
