#!/usr/bin/env python3
"""Provision live GNS3 nodes with HashiCorp Consul v2.1.1, backend services, and routed L3 fabric."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-consul-dynamic-service-mesh-dns-automation"
CONSUL_VERSION = os.environ.get("CONSUL_VERSION", "2.1.1")
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = BASE_DIR / "configs"


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_containers():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found; run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    return pid, {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed on {cid[:12]}:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.stdout.strip()


def dcp(local_path, cid, remote_path):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure L3 addressing & routing across 3 routed zones
    dexec(
        cids["Core-FRR"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.26.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.26.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.26.30.1/24 dev eth2",
    )
    dexec(
        cids["App-Node-A"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.26.11/24 dev eth0; "
        "ip route replace default via 172.16.26.1",
    )
    dexec(
        cids["App-Node-B"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.26.12/24 dev eth0; "
        "ip route replace default via 172.16.26.1",
    )
    dexec(
        cids["Client-Edge"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.26.30.10/24 dev eth0; "
        "ip route replace default via 10.26.30.1",
    )
    dexec(
        cids["Consul-Server"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.26.10.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true; "
        "ip route replace 172.16.26.0/24 via 10.26.10.1; "
        "ip route replace 10.26.30.0/24 via 10.26.10.1",
    )
    print("[1/5] Configured L3 addressing: Control (10.26.10.0/24), Backends (172.16.26.0/24), Client (10.26.30.0/24)")

    # 2. Download HashiCorp Consul binary on Consul-Server via temporary OOB-NAT
    cs_cid = cids["Consul-Server"]
    has_consul = dexec(cs_cid, "test -x /usr/local/bin/consul && echo yes || echo no")
    if has_consul != "yes":
        print(f"[2/5] Installing curl/unzip & downloading Consul v{CONSUL_VERSION} via OOB-NAT...")
        dexec(
            cs_cid,
            f"apk add --no-cache curl unzip ca-certificates >/dev/null && "
            f"mkdir -p /etc/consul.d /var/lib/consul /tmp/cdl && "
            f"curl -fsSL https://releases.hashicorp.com/consul/{CONSUL_VERSION}/consul_{CONSUL_VERSION}_linux_amd64.zip -o /tmp/cdl/consul.zip && "
            f"unzip -oq /tmp/cdl/consul.zip -d /usr/local/bin && "
            f"chmod +x /usr/local/bin/consul && rm -rf /tmp/cdl",
        )
    else:
        dexec(cs_cid, "mkdir -p /etc/consul.d /var/lib/consul")
    print("[2/5] Consul binary ready:", dexec(cs_cid, "/usr/local/bin/consul version | head -n 1"))

    # Bring down temporary OOB-NAT link so tests run 100% air-gapped!
    dexec(cs_cid, "ip link set eth1 down; ip route replace default via 10.26.10.1")

    # 3. Start healthy backend Corp API services on App-Node-A (.11) and App-Node-B (.12)
    for name, ip in [("App-Node-A", "172.16.26.11"), ("App-Node-B", "172.16.26.12")]:
        cid = cids[name]
        dcp(CFG_DIR / "backend_api.py", cid, "/usr/local/bin/backend_api.py")
        dexec(cid, "killall python3 2>/dev/null || true")
        dstart(cid, f"NODE_ID={name} NODE_IP={ip} python3 /usr/local/bin/backend_api.py >/tmp/backend_api.log 2>&1")
    print("[3/5] Started backend Corp API services on App-Node-A (.11:8080) & App-Node-B (.12:8080)")

    # 4. Deploy consul-server.hcl & start Consul Server (:8500 HTTP API + :8600 DNS)
    dcp(CFG_DIR / "consul-server.hcl", cs_cid, "/etc/consul.d/consul-server.hcl")
    dexec(cs_cid, "(killall consul 2>/dev/null || true); rm -rf /var/lib/consul/* /tmp/consul.log")
    dstart(cs_cid, "/usr/local/bin/consul agent -config-file=/etc/consul.d/consul-server.hcl >/tmp/consul.log 2>&1")
    time.sleep(5)
    print("[4/5] Consul Server elected Raft leader:", dexec(cs_cid, "curl -fsS http://127.0.0.1:8500/v1/status/leader"))

    # 5. Register both backend services with active 2s HTTP health checks & seed NetOps KV policy
    dcp(CFG_DIR / "service-app-a.json", cs_cid, "/tmp/service-app-a.json")
    dcp(CFG_DIR / "service-app-b.json", cs_cid, "/tmp/service-app-b.json")
    dexec(
        cs_cid,
        "curl -fsS -X PUT --data @/tmp/service-app-a.json http://127.0.0.1:8500/v1/agent/service/register && "
        "curl -fsS -X PUT --data @/tmp/service-app-b.json http://127.0.0.1:8500/v1/agent/service/register && "
        "curl -fsS -X PUT -d '65260' http://127.0.0.1:8500/v1/kv/netops/bgp/local_asn >/dev/null && "
        "curl -fsS -X PUT -d 'strict-zero-trust' http://127.0.0.1:8500/v1/kv/netops/policy/mode >/dev/null",
    )
    time.sleep(4)
    print("[5/5] Registered corp-api-node-a & corp-api-node-b + seeded NetOps KV keys!")


if __name__ == "__main__":
    main()
