#!/usr/bin/env python3
"""Configure vyos-edge and vyos-peer via GNS3 telnet console, printing any commit output."""
import configparser, json, os, pathlib, socket, time, requests, urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

PROJECT_NAME = "opentofu-vyos-drift-qwen"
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

def run_console(port, hostname, cmds):
    print(f"=== [{hostname}] console :{port} ===", flush=True)
    sock = socket.create_connection(("127.0.0.1", port), timeout=15)
    sock.settimeout(1.0)
    def recv_all(wait=0.5):
        out = ""
        end = time.time() + wait
        while time.time() < end:
            try:
                d = sock.recv(4096)
                if not d: break
                out += d.decode("utf-8", errors="ignore")
            except socket.timeout:
                pass
        return out
    def send_wait(cmd, expect, timeout=45):
        sock.sendall((cmd + "\r\n").encode())
        buf = ""
        deadline = time.time() + timeout
        while time.time() < deadline:
            buf += recv_all(0.4)
            for e in expect:
                if e in buf:
                    return buf
        raise TimeoutError(f"[{hostname}] cmd={cmd!r} timeout; buf={buf[-400:]!r}")

    sock.sendall(b"\r\n")
    init = recv_all(1.5)
    if "login:" in init:
        send_wait("vyos", ["Password:"])
        send_wait(LAB_PW, [":~$", "# "])
    elif "#" in init:
        send_wait("discard", ["# "])
        send_wait("exit", [":~$"])

    # Make sure we're at operational prompt
    b = send_wait("", [":~$", "# "])
    if "# " in b:
        send_wait("discard", ["# "])
        send_wait("exit", [":~$"])

    send_wait("configure", ["# "])
    for c in cmds:
        out = send_wait(c, ["# "], timeout=60)
        # Print errors or commit messages
        for line in out.splitlines():
            ls = line.strip()
            if any(k in ls.lower() for k in ["error", "invalid", "failed", "warning", "saving", "done", "commit"]):
                print(f"  [{hostname}] {ls}", flush=True)
    send_wait("exit", [":~$"], timeout=30)
    sock.close()
    print(f"[{hostname}] Done!", flush=True)

base, s = load_gns3()
pid = [p["project_id"] for p in s.get(f"{base}/projects").json() if p["name"] == PROJECT_NAME][0]
nodes = {n["name"]: n for n in s.get(f"{base}/projects/{pid}/nodes").json()}

common = lambda hn, mgmt, transit, tdesc: [
    f"set system host-name {hn}",
    f"set interfaces ethernet eth0 address {mgmt}/24",
    "set interfaces ethernet eth0 description 'MGMT-to-virbr0'",
    f"set interfaces ethernet eth1 address {transit}/30",
    f"set interfaces ethernet eth1 description '{tdesc}'",
    "set protocols static route 0.0.0.0/0 next-hop 192.168.122.1",
    "set service ssh port 22",
    f"set service https api keys id tofu key '{API_KEY}'",
    f"set service https listen-address {mgmt}",
    "set service https allow-client address 192.168.122.0/24",
]

run_console(
    nodes["vyos-edge"]["console"], "vyos-edge",
    common("vyos-edge", "192.168.122.101", "10.10.12.1", "transit-to-vyos-peer") + [
        "set interfaces loopback lo address 10.255.0.1/32",
        "commit",
        "save",
    ]
)

run_console(
    nodes["vyos-peer"]["console"], "vyos-peer",
    common("vyos-peer", "192.168.122.102", "10.10.12.2", "transit-to-vyos-edge") + [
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
        "commit",
        "save",
    ]
)

time.sleep(2)
print("=== TESTING HTTPS API & PING ===", flush=True)
for name, ip in [("vyos-edge", "192.168.122.101"), ("vyos-peer", "192.168.122.102")]:
    try:
        r = requests.post(
            f"https://{ip}/retrieve",
            data={"data": json.dumps({"op": "showConfig", "path": ["system", "host-name"]}), "key": API_KEY},
            verify=False, timeout=10
        )
        print(f"  {name} ({ip}) HTTPS status={r.status_code} body={r.text[:200]}", flush=True)
    except Exception as e:
        print(f"  {name} ({ip}) HTTPS ERROR: {e}", flush=True)
