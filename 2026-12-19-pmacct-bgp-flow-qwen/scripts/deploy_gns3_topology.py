#!/usr/bin/env python3
"""Deploy and bootstrap the 5-node real FRR + pmacct + softflowd GNS3 topology."""

import argparse
import configparser
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import requests

REPO_DIR = Path.home() / "pmacct-bgp-flow-qwen"
CONFIGS_DIR = REPO_DIR / "configs"
DATA_DIR = REPO_DIR / "data"
PROJECT_NAME = "pmacct-bgp-flow-qwen"


def load_gns3_client():
    cfg_path = Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf"
    cfg = configparser.ConfigParser()
    cfg.read(cfg_path)
    proto = cfg.get("Server", "protocol", fallback="http")
    host = cfg.get("Server", "host", fallback="127.0.0.1")
    port = cfg.get("Server", "port", fallback="3080")
    base_url = f"{proto}://{host}:{port}"
    auth = None
    if cfg.getboolean("Server", "auth", fallback=False):
        auth = (cfg.get("Server", "user"), cfg.get("Server", "password"))
    sess = requests.Session()
    sess.auth = auth
    return base_url, sess


def api(sess, method, url, **kwargs):
    r = sess.request(method, url, timeout=30, **kwargs)
    if r.status_code >= 400:
        raise RuntimeError(f"GNS3 API {method} {url} failed ({r.status_code}): {r.text}")
    if r.text.strip():
        return r.json()
    return None


def ensure_template(base, sess, name, image, adapters, symbol, category):
    templates = api(sess, "GET", f"{base}/v2/templates")
    for t in templates:
        if t["name"] == name:
            return t
    payload = {
        "name": name,
        "template_type": "docker",
        "compute_id": "local",
        "image": image,
        "adapters": adapters,
        "console_type": "telnet",
        "console_auto_start": False,
        "symbol": symbol,
        "category": category,
    }
    return api(sess, "POST", f"{base}/v2/templates", json=payload)


def docker_exec(cid, cmd, check=True):
    res = subprocess.run(
        ["docker", "exec", cid, "bash", "-lc", cmd],
        capture_output=True,
        text=True,
    )
    if check and res.returncode != 0:
        raise RuntimeError(
            f"docker exec failed on {cid[:12]}: {cmd}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res


def docker_cp(src_path, cid, dst_path):
    data = Path(src_path).read_bytes()
    subprocess.run(
        ["docker", "exec", "-i", cid, "bash", "-lc", f"cat > {dst_path}"],
        input=data,
        check=True,
    )


def write_interfaces_file(node_dir, content):
    iface_path = Path(node_dir) / "etc" / "network" / "interfaces"
    iface_path.parent.mkdir(parents=True, exist_ok=True)
    iface_path.write_text(content, encoding="utf-8")


INTERFACES_MAP = {
    "client": """auto lo
iface lo inet loopback

auto eth0
iface eth0 inet static
    address 10.10.1.10
    netmask 255.255.255.0
    gateway 10.10.1.1
""",
    "edge-rtr": """auto lo
iface lo inet loopback

auto eth0
iface eth0 inet static
    address 10.10.1.1
    netmask 255.255.255.0
    up sysctl -w net.ipv4.ip_forward=1 || true

auto eth1
iface eth1 inet static
    address 10.10.12.1
    netmask 255.255.255.252

auto eth2
iface eth2 inet static
    address 10.10.13.1
    netmask 255.255.255.252

auto eth3
iface eth3 inet static
    address 10.10.99.1
    netmask 255.255.255.0
""",
    "peer-as65002": """auto lo
iface lo inet loopback
    up ip addr replace 198.51.100.10/24 dev lo || true

auto eth0
iface eth0 inet static
    address 10.10.12.2
    netmask 255.255.255.252
""",
    "peer-as65003": """auto lo
iface lo inet loopback
    up ip addr replace 203.0.113.20/24 dev lo || true

auto eth0
iface eth0 inet static
    address 10.10.13.2
    netmask 255.255.255.252
""",
    "collector": """auto lo
iface lo inet loopback

auto eth0
iface eth0 inet static
    address 10.10.99.2
    netmask 255.255.255.0
    gateway 10.10.99.1
""",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recreate", action="store_true", help="Delete and recreate GNS3 project")
    args = parser.parse_args()

    base, sess = load_gns3_client()
    ver = api(sess, "GET", f"{base}/v2/version")
    print(f"[+] Connected to GNS3 server {ver['version']}")

    t_frr = ensure_template(
        base, sess, "pmacct-lab-frr", "pmacct-lab-frr:latest", 4, ":/symbols/router.svg", "router"
    )
    t_col = ensure_template(
        base, sess, "pmacct-lab-collector", "pmacct-lab-collector:latest", 1, ":/symbols/server.svg", "guest"
    )
    t_cli = ensure_template(
        base, sess, "pmacct-lab-client", "pmacct-lab-client:latest", 1, ":/symbols/computer.svg", "guest"
    )
    print("[+] Docker templates ready")

    projects = api(sess, "GET", f"{base}/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)

    if proj and args.recreate:
        print(f"[*] Recreating existing project {proj['project_id']}")
        if proj["status"] == "opened":
            api(sess, "POST", f"{base}/v2/projects/{proj['project_id']}/nodes/stop")
            api(sess, "POST", f"{base}/v2/projects/{proj['project_id']}/close")
        api(sess, "DELETE", f"{base}/v2/projects/{proj['project_id']}")
        proj = None

    if not proj:
        proj = api(sess, "POST", f"{base}/v2/projects", json={"name": PROJECT_NAME})
        print(f"[+] Created GNS3 project {PROJECT_NAME} ({proj['project_id']})")
    else:
        if proj["status"] != "opened":
            proj = api(sess, "POST", f"{base}/v2/projects/{proj['project_id']}/open")
        print(f"[+] Opened existing GNS3 project {PROJECT_NAME} ({proj['project_id']})")

    pid = proj["project_id"]
    nodes = {n["name"]: n for n in api(sess, "GET", f"{base}/v2/projects/{pid}/nodes")}

    node_specs = [
        ("client", t_cli["template_id"], -340, 0, 1),
        ("edge-rtr", t_frr["template_id"], 0, 0, 4),
        ("peer-as65002", t_frr["template_id"], 340, -160, 1),
        ("peer-as65003", t_frr["template_id"], 340, 160, 1),
        ("collector", t_col["template_id"], 0, 220, 1),
    ]

    for name, tid, x, y, adapters in node_specs:
        if name not in nodes:
            n = api(
                sess,
                "POST",
                f"{base}/v2/projects/{pid}/templates/{tid}",
                json={"x": x, "y": y, "compute_id": "local"},
            )
            n = api(
                sess,
                "PUT",
                f"{base}/v2/projects/{pid}/nodes/{n['node_id']}",
                json={"name": name, "x": x, "y": y, "properties": {"adapters": adapters}},
            )
            nodes[name] = n
            print(f"[+] Created node {name} ({n['node_id']}, adapters={adapters})")

    # Create links if missing
    existing_links = api(sess, "GET", f"{base}/v2/projects/{pid}/links")
    existing_pairs = set()
    for lk in existing_links:
        ep = tuple(sorted((e["node_id"], e["adapter_number"], e["port_number"]) for e in lk["nodes"]))
        existing_pairs.add(ep)

    desired_links = [
        ("client", 0, 0, "edge-rtr", 0, 0),
        ("edge-rtr", 1, 0, "peer-as65002", 0, 0),
        ("edge-rtr", 2, 0, "peer-as65003", 0, 0),
        ("edge-rtr", 3, 0, "collector", 0, 0),
    ]
    for a_name, a_ad, a_pt, b_name, b_ad, b_pt in desired_links:
        ep = tuple(sorted([(nodes[a_name]["node_id"], a_ad, a_pt), (nodes[b_name]["node_id"], b_ad, b_pt)]))
        if ep not in existing_pairs:
            api(
                sess,
                "POST",
                f"{base}/v2/projects/{pid}/links",
                json={
                    "nodes": [
                        {"node_id": nodes[a_name]["node_id"], "adapter_number": a_ad, "port_number": a_pt},
                        {"node_id": nodes[b_name]["node_id"], "adapter_number": b_ad, "port_number": b_pt},
                    ]
                },
            )
            print(f"[+] Linked {a_name}:eth{a_ad} <-> {b_name}:eth{b_ad}")

    # Write persistent /etc/network/interfaces before starting nodes
    for name, n in nodes.items():
        write_interfaces_file(n["node_directory"], INTERFACES_MAP[name])

    # Start all nodes
    print("[*] Starting all 5 GNS3 nodes...")
    api(sess, "POST", f"{base}/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    # Refresh node info to get container_ids
    nodes = {n["name"]: n for n in api(sess, "GET", f"{base}/v2/projects/{pid}/nodes")}
    for name, n in nodes.items():
        if n["status"] != "started":
            raise RuntimeError(f"Node {name} failed to start: status={n['status']}")
        print(f"[+] Node {name} running (container={n['properties']['container_id'][:12]})")

    # Configure interfaces idempotently inside containers (in case nodes were already started)
    cids = {name: n["properties"]["container_id"] for name, n in nodes.items()}

    docker_exec(
        cids["client"],
        "ip link set eth0 up; ip addr replace 10.10.1.10/24 dev eth0; ip route replace default via 10.10.1.1",
    )
    docker_exec(
        cids["edge-rtr"],
        "sysctl -w net.ipv4.ip_forward=1; "
        "ip link set eth0 up; ip addr replace 10.10.1.1/24 dev eth0; "
        "ip link set eth1 up; ip addr replace 10.10.12.1/30 dev eth1; "
        "ip link set eth2 up; ip addr replace 10.10.13.1/30 dev eth2; "
        "ip link set eth3 up; ip addr replace 10.10.99.1/24 dev eth3",
    )
    docker_exec(
        cids["peer-as65002"],
        "sysctl -w net.ipv4.ip_forward=1; "
        "ip link set eth0 up; ip addr replace 10.10.12.2/30 dev eth0; "
        "ip addr replace 198.51.100.10/24 dev lo",
    )
    docker_exec(
        cids["peer-as65003"],
        "sysctl -w net.ipv4.ip_forward=1; "
        "ip link set eth0 up; ip addr replace 10.10.13.2/30 dev eth0; "
        "ip addr replace 203.0.113.20/24 dev lo",
    )
    docker_exec(
        cids["collector"],
        "ip link set eth0 up; ip addr replace 10.10.99.2/24 dev eth0; ip route replace default via 10.10.99.1",
    )

    # Deploy FRR configs and start FRR daemons on all 3 routers
    for rname in ("edge-rtr", "peer-as65002", "peer-as65003"):
        cid = cids[rname]
        docker_cp(CONFIGS_DIR / f"{rname}-frr.conf", cid, "/etc/frr/frr.conf")
        docker_exec(
            cid,
            "sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons; "
            "chown -R frr:frr /etc/frr /var/run/frr; "
            "mkdir -p /var/log/frr && chown -R frr:frr /var/log/frr; "
            "/usr/lib/frr/frrinit.sh restart >/dev/null 2>&1 || /usr/lib/frr/frrinit.sh start",
        )
        print(f"[+] FRR started on {rname}")

    # Start iperf3 servers on peer-as65002 and peer-as65003
    docker_exec(cids["peer-as65002"], "pkill -x iperf3 || true; sleep 0.5; iperf3 -s -B 198.51.100.10 -D --logfile /var/log/iperf3.log")
    docker_exec(cids["peer-as65003"], "pkill -x iperf3 || true; sleep 0.5; iperf3 -s -B 203.0.113.20 -D --logfile /var/log/iperf3.log")
    print("[+] iperf3 servers started on peer-as65002 (198.51.100.10) and peer-as65003 (203.0.113.20)")

    # Deploy pmacct nfacctd config & SQLite3 schema on collector
    col_cid = cids["collector"]
    docker_cp(CONFIGS_DIR / "nfacctd.conf", col_cid, "/etc/pmacct/nfacctd.conf")
    docker_cp(CONFIGS_DIR / "schema.sql", col_cid, "/etc/pmacct/schema.sql")
    docker_exec(
        col_cid,
        "pkill -x nfacctd || true; sleep 1; "
        "mkdir -p /var/lib/pmacct && chmod 755 /var/lib/pmacct; "
        "sqlite3 /var/lib/pmacct/bgp_flows.db < /etc/pmacct/schema.sql; "
        "chmod 644 /var/lib/pmacct/bgp_flows.db; "
        "nfacctd -f /etc/pmacct/nfacctd.conf; "
        "sleep 1; pgrep -af nfacctd",
    )
    print("[+] pmacct nfacctd started on collector (10.10.99.2:179 BGP, :2055 NetFlow v9)")

    # Start softflowd on edge-rtr eth0
    docker_exec(
        cids["edge-rtr"],
        "pkill -x softflowd || true; sleep 1; "
        "softflowd -i eth0 -n 10.10.99.2:2055 -v 9 "
        "-t maxlife=10 -t expint=5 -t general=10 -t tcp=10 -t udp=10 -t icmp=10 "
        "-p /var/run/softflowd.pid -c /var/run/softflowd.ctl ip; "
        "sleep 1; pgrep -af softflowd",
    )
    print("[+] softflowd started on edge-rtr (eth0 -> 10.10.99.2:2055 NetFlow v9)")

    # Resolve collector host-mounted volume path for /var/lib/pmacct/bgp_flows.db
    col_dir = Path(nodes["collector"]["node_directory"])
    host_pmacct_dir = col_dir / "var" / "lib" / "pmacct"
    host_db_path = host_pmacct_dir / "bgp_flows.db"
    if not host_db_path.exists():
        # Inspect docker mount directly as fallback
        ins = subprocess.run(
            ["docker", "inspect", col_cid, "--format", "{{json .Mounts}}"],
            capture_output=True,
            text=True,
            check=True,
        )
        mounts = json.loads(ins.stdout)
        for m in mounts:
            if m.get("Destination") == "/gns3volumes/var/lib/pmacct":
                host_pmacct_dir = Path(m["Source"])
                host_db_path = host_pmacct_dir / "bgp_flows.db"
                break

    if not host_db_path.exists():
        raise RuntimeError(f"Collector host DB not found at {host_db_path}")

    subprocess.run(["sudo", "chmod", "755", str(host_pmacct_dir)], check=True)
    subprocess.run(["sudo", "chmod", "644", str(host_db_path)], check=True)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    repo_db_link = DATA_DIR / "bgp_flows.db"
    if repo_db_link.is_symlink() or repo_db_link.exists():
        repo_db_link.unlink()
    repo_db_link.symlink_to(host_db_path)

    subprocess.run(["sudo", "mkdir", "-p", "/var/lib/pmacct"], check=True)
    subprocess.run(["sudo", "ln", "-sfn", str(host_db_path), "/var/lib/pmacct/bgp_flows.db"], check=True)

    # Persist node metadata (NO secrets)
    meta = {
        "project_name": PROJECT_NAME,
        "project_id": pid,
        "project_path": proj["path"],
        "host_db_path": str(host_db_path),
        "repo_db_symlink": str(repo_db_link),
        "nodes": {
            name: {
                "node_id": n["node_id"],
                "container_id": n["properties"]["container_id"],
                "node_directory": n["node_directory"],
                "x": n["x"],
                "y": n["y"],
            }
            for name, n in nodes.items()
        },
    }
    (DATA_DIR / "gns3_nodes.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Symlinked {repo_db_link} -> {host_db_path}")
    print(f"[+] Symlinked /var/lib/pmacct/bgp_flows.db -> {host_db_path}")
    print(f"[+] Saved topology metadata to {DATA_DIR / 'gns3_nodes.json'}")


if __name__ == "__main__":
    main()
