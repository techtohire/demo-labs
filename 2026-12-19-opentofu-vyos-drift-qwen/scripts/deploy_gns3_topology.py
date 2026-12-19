#!/usr/bin/env python3
"""Deploy 2 real VyOS rolling QEMU routers in GNS3 connected to virbr0 (nat0) + direct transit link."""
import configparser, json, os, pathlib, socket, sys, time
import requests, urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

PROJECT_NAME = "opentofu-vyos-drift-qwen"
VYOS_IMAGE = "vyos-rolling-2026.12.15-0019-rolling.qcow2"
QEMU_BIN = "/usr/bin/qemu-system-x86_64"
LAB_PW = os.environ.get("VYOS_LAB_PASSWORD", "NetOpsLab2026!")
API_KEY = os.environ.get("VYOS_API_KEY", "vyos-tofu-lab-key-2026")

def load_gns3():
    cfg = configparser.ConfigParser()
    cfg.read(pathlib.Path.home() / ".config/GNS3/2.2/gns3_server.conf")
    host = cfg.get("Server", "host", fallback="127.0.0.1")
    if host == "localhost": host = "127.0.0.1"
    port = cfg.get("Server", "port", fallback="3080")
    s = requests.Session()
    if cfg.getboolean("Server", "auth", fallback=False):
        s.auth = (cfg.get("Server", "user"), cfg.get("Server", "password"))
    return f"http://{host}:{port}/v2", s

def api(s, method, url, **kw):
    r = s.request(method, url, timeout=30, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"GNS3 {method} {url} -> {r.status_code}: {r.text[:400]}")
    return r.json() if r.text.strip() else None

def ensure_project(base, s):
    for p in api(s, "GET", f"{base}/projects"):
        if p["name"] == PROJECT_NAME:
            if p["status"] != "opened":
                api(s, "POST", f"{base}/projects/{p['project_id']}/open")
            api(s, "PUT", f"{base}/projects/{p['project_id']}", json={"show_interface_labels": True})
            return p["project_id"]
    p = api(s, "POST", f"{base}/projects", json={"name": PROJECT_NAME, "show_interface_labels": True})
    return p["project_id"]

def find_node(nodes, name):
    for n in nodes:
        if n["name"] == name:
            return n
    return None

def link_exists(links, n1, a1, p1, n2, a2, p2):
    target = {(n1, a1, p1), (n2, a2, p2)}
    for lk in links:
        ends = {(e["node_id"], e["adapter_number"], e["port_number"]) for e in lk["nodes"]}
        if ends == target:
            return True
    return False

def serial_configure(console_port, hostname, mgmt_ip, transit_ip, transit_desc, extra_cmds):
    print(f"[{hostname}] Connecting to serial console 127.0.0.1:{console_port}...", flush=True)
    sock = socket.create_connection(("127.0.0.1", console_port), timeout=15)
    sock.settimeout(2.0)
    buf = ""
    def drain(wait=0.5):
        nonlocal buf
        end = time.time() + wait
        while time.time() < end:
            try:
                data = sock.recv(4096)
                if not data: break
                buf += data.decode("utf-8", errors="ignore")
            except socket.timeout:
                pass
    def send(line):
        sock.sendall((line + "\r\n").encode())
    def wait_for(patterns, timeout=180):
        nonlocal buf
        deadline = time.time() + timeout
        while time.time() < deadline:
            drain(0.6)
            for p in patterns:
                if p in buf:
                    idx = buf.rfind(p)
                    buf = buf[idx + len(p):]
                    return p
            send("")
        raise TimeoutError(f"[{hostname}] Timed out waiting for {patterns}; tail={buf[-300:]!r}")

    p = wait_for(["login:", "@vyos:~$", f"@{hostname}:~$"], timeout=180)
    if p == "login:":
        send("vyos")
        wait_for(["Password:"], timeout=30)
        send(LAB_PW)
        wait_for([":~$"], timeout=30)
    print(f"[{hostname}] Logged in! Applying base bootstrap config...", flush=True)
    cmds = [
        "configure",
        f"set system host-name {hostname}",
        f"set interfaces ethernet eth0 address {mgmt_ip}/24",
        "set interfaces ethernet eth0 description 'MGMT-to-virbr0'",
        f"set interfaces ethernet eth1 address {transit_ip}/30",
        f"set interfaces ethernet eth1 description '{transit_desc}'",
        "set protocols static route 0.0.0.0/0 next-hop 192.168.122.1",
        "set service ssh port 22",
        "set service https api rest",
        f"set service https api keys id tofu key '{API_KEY}'",
        f"set service https listen-address {mgmt_ip}",
        "set service https allow-client address 192.168.122.0/24",
        "set service https allow-client address 127.0.0.1/32",
    ] + extra_cmds + [
        "commit",
        "save",
        "exit",
    ]
    for c in cmds:
        send(c)
        time.sleep(0.35)
        drain(0.25)
    wait_for([":~$"], timeout=60)
    print(f"[{hostname}] Bootstrap committed & saved!", flush=True)
    sock.close()

def main():
    base, s = load_gns3()
    pid = ensure_project(base, s)
    print(f"Project {PROJECT_NAME}: {pid}", flush=True)
    nodes = api(s, "GET", f"{base}/projects/{pid}/nodes")

    nat0 = find_node(nodes, "nat0")
    if not nat0:
        nat0 = api(s, "POST", f"{base}/projects/{pid}/nodes", json={
            "name": "nat0", "node_type": "nat", "compute_id": "local", "x": 0, "y": -220
        })
    sw = find_node(nodes, "mgmt-sw")
    if not sw:
        sw = api(s, "POST", f"{base}/projects/{pid}/nodes", json={
            "name": "mgmt-sw", "node_type": "ethernet_switch", "compute_id": "local", "x": 0, "y": -100
        })
    def ensure_vyos(name, x, y, mac):
        n = find_node(nodes, name)
        if not n:
            n = api(s, "POST", f"{base}/projects/{pid}/nodes", json={
                "name": name,
                "node_type": "qemu",
                "compute_id": "local",
                "x": x, "y": y,
                "console_type": "telnet",
                "properties": {
                    "qemu_path": QEMU_BIN,
                    "ram": 1280,
                    "cpus": 2,
                    "adapters": 2,
                    "adapter_type": "virtio-net-pci",
                    "mac_address": mac,
                    "hda_disk_image": VYOS_IMAGE,
                    "hda_disk_interface": "virtio",
                    "options": "-nographic -enable-kvm -cpu host",
                    "cpu_throttling": 0,
                    "process_priority": "normal",
                }
            })
        return n

    edge = ensure_vyos("vyos-edge", -220, 80, "0c:42:00:00:41:00")
    peer = ensure_vyos("vyos-peer", 220, 80, "0c:42:00:00:42:00")

    links = api(s, "GET", f"{base}/projects/{pid}/links")
    desired_links = [
        (nat0["node_id"], 0, 0, sw["node_id"], 0, 0),
        (edge["node_id"], 0, 0, sw["node_id"], 0, 1),
        (peer["node_id"], 0, 0, sw["node_id"], 0, 2),
        (edge["node_id"], 1, 0, peer["node_id"], 1, 0),
    ]
    for n1, a1, p1, n2, a2, p2 in desired_links:
        if not link_exists(links, n1, a1, p1, n2, a2, p2):
            api(s, "POST", f"{base}/projects/{pid}/links", json={
                "nodes": [
                    {"node_id": n1, "adapter_number": a1, "port_number": p1},
                    {"node_id": n2, "adapter_number": a2, "port_number": p2},
                ]
            })

    api(s, "POST", f"{base}/projects/{pid}/nodes/start")
    time.sleep(5)
    nodes = api(s, "GET", f"{base}/projects/{pid}/nodes")
    edge = find_node(nodes, "vyos-edge")
    peer = find_node(nodes, "vyos-peer")
    print(f"vyos-edge status={edge['status']} console={edge['console']}", flush=True)
    print(f"vyos-peer status={peer['status']} console={peer['console']}", flush=True)

    serial_configure(
        edge["console"], "vyos-edge", "192.168.122.101", "10.10.12.1", "transit-to-vyos-peer",
        [
            "set interfaces loopback lo address 10.255.0.1/32",
        ]
    )
    serial_configure(
        peer["console"], "vyos-peer", "192.168.122.102", "10.10.12.2", "transit-to-vyos-edge",
        [
            "set interfaces loopback lo address 10.255.0.2/32",
            "set interfaces dummy dum0 address 198.51.100.1/24",
            "set interfaces dummy dum0 description 'Peer-Customer-Prefix'",
            "set protocols bgp system-as 65002",
            "set protocols bgp parameters router-id 10.255.0.2",
            "set protocols bgp neighbor 10.10.12.1 remote-as 65001",
            "set protocols bgp neighbor 10.10.12.1 description 'eBGP-to-vyos-edge'",
            "set protocols bgp neighbor 10.10.12.1 address-family ipv4-unicast",
            "set protocols bgp address-family ipv4-unicast network 198.51.100.0/24",
            "set protocols bgp address-family ipv4-unicast network 10.255.0.2/32",
        ]
    )
    print("Topology deployed and bootstrapped! Testing HTTPS API reachability...", flush=True)
    for name, ip in [("vyos-edge", "192.168.122.101"), ("vyos-peer", "192.168.122.102")]:
        r = requests.post(
            f"https://{ip}/retrieve",
            data={"data": json.dumps({"op": "showConfig", "path": ["system", "host-name"]}), "key": API_KEY},
            verify=False, timeout=15
        )
        print(f"  {name} ({ip}) HTTPS API status={r.status_code} body={r.text[:200]}", flush=True)

if __name__ == "__main__":
    main()
