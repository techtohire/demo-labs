#!/usr/bin/env python3
"""Automated 6-check verification for HashiCorp Consul v2.1.1 Dynamic Service Discovery & DNS Failover Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-consul-dynamic-service-mesh-dns-automation"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def get_lab():
    projs = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = api("GET", f"/projects/{pid}/nodes")
    links = api("GET", f"/projects/{pid}/links")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}
    nids = {n["name"]: n["node_id"] for n in nodes}
    dns_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["Core-FRR"] in ids and nids["Consul-Server"] in ids:
            dns_link = lk["link_id"]
            break
    return pid, cids, dns_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def dns_query_a(client_cid, server_ip, port, qname):
    """Zero-dependency pure-Python UDP DNS A-record query executed inside Client-Edge."""
    py = f"""
import json, socket, struct
qname = {qname!r}
tid = 0x2626
hdr = struct.pack('!HHHHHH', tid, 0x0100, 1, 0, 0, 0)
q = b''.join(bytes([len(p)]) + p.encode() for p in qname.strip('.').split('.')) + b'\\x00' + struct.pack('!HH', 1, 1)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3.0)
s.sendto(hdr + q, ({server_ip!r}, {port}))
data, _ = s.recvfrom(4096)
ancount = struct.unpack('!H', data[6:8])[0]
pos = len(hdr) + len(q)
ips = []
for _ in range(ancount):
    if data[pos] & 0xC0 == 0xC0:
        pos += 2
    else:
        while data[pos] != 0:
            pos += data[pos] + 1
        pos += 1
    rtype, rclass, ttl, rdlen = struct.unpack('!HHIH', data[pos:pos+10])
    pos += 10
    if rtype == 1 and rdlen == 4:
        ips.append(socket.inet_ntoa(data[pos:pos+4]))
    pos += rdlen
print(json.dumps(sorted(ips)))
"""
    r = dexec(client_cid, f"python3 - <<'EOF'\n{py}\nEOF")
    return json.loads(r.stdout.strip())


def main():
    pid, cids, dns_link = get_lab()
    cs, app_a, app_b, cli = cids["Consul-Server"], cids["App-Node-A"], cids["App-Node-B"], cids["Client-Edge"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: Consul v2.1.1 Raft leader elected & air-gapped OOB-NAT
    ver = dexec(cs, "/usr/local/bin/consul version | head -n 1").stdout.strip()
    leader = dexec(cs, "curl -fsS http://127.0.0.1:8500/v1/status/leader").stdout.strip()
    oob_state = dexec(cs, "cat /sys/class/net/eth1/operstate").stdout.strip()
    c1_ok = ("Consul v2." in ver) and ("10.26.10.10:8300" in leader) and (oob_state == "down")
    record(1, "Consul v2.1.1 Raft leader elected & air-gapped OOB-NAT", c1_ok,
           f"ver={ver} | leader={leader} | OOB-eth1={oob_state}")

    # Start GNS3 wire capture on Consul-Server:eth0 <-> Core-FRR:eth0
    try:
        api("POST", f"/projects/{pid}/links/{dns_link}/stop_capture")
    except Exception:
        pass
    api("POST", f"/projects/{pid}/links/{dns_link}/start_capture",
        {"capture_file_name": "consul-dns-failover.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1)

    # CHECK 2: Baseline dual-node healthy DNS discovery across routed Core-FRR
    base_ips = dns_query_a(cli, "10.26.10.10", 8600, "corp-api.service.consul")
    c2_ok = base_ips == ["172.16.26.11", "172.16.26.12"]
    record(2, "Routed Consul DNS returns both healthy backends (A records)", c2_ok,
           f"corp-api.service.consul -> {base_ips}")

    # CHECK 3: Live Fault Injection — crash App-Node-A (.11) & verify Consul auto-removes it from DNS!
    dexec(app_a, "killall python3 2>/dev/null || true")
    failover_ips = []
    for _ in range(10):
        time.sleep(1.5)
        failover_ips = dns_query_a(cli, "10.26.10.10", 8600, "corp-api.service.consul")
        if failover_ips == ["172.16.26.12"]:
            break
    # Verify Client-Edge can hit the surviving DNS-resolved IP directly
    live_hit = dexec(cli, f"python3 -c \"import urllib.request; print(urllib.request.urlopen('http://{failover_ips[0]}:8080/api', timeout=2).read().decode())\"").stdout.strip() if failover_ips else ""
    c3_ok = (failover_ips == ["172.16.26.12"]) and ("App-Node-B" in live_hit)
    record(3, "Live App-Node-A crash triggers automatic Consul DNS failover to .12", c3_ok,
           f"failover_dns={failover_ips} | surviving_api={live_hit}")

    # CHECK 4: Automated Self-Healing — restart App-Node-A (.11) & verify automatic re-admission!
    dstart(app_a, "NODE_ID=App-Node-A NODE_IP=172.16.26.11 python3 /usr/local/bin/backend_api.py >/tmp/backend_api.log 2>&1")
    healed_ips = []
    for _ in range(10):
        time.sleep(1.5)
        healed_ips = dns_query_a(cli, "10.26.10.10", 8600, "corp-api.service.consul")
        if healed_ips == ["172.16.26.11", "172.16.26.12"]:
            break
    c4_ok = healed_ips == ["172.16.26.11", "172.16.26.12"]
    record(4, "Self-healing restart automatically re-admits App-Node-A (.11) to DNS", c4_ok,
           f"healed_dns={healed_ips}")

    # CHECK 5: Consul KV NetOps dynamic config automation + ModifyIndex versioning
    kv_before = json.loads(dexec(cs, "curl -fsS 'http://127.0.0.1:8500/v1/kv/netops/?recurse=true'").stdout)
    dexec(cs, "curl -fsS -X PUT -d 'canary-drain' http://127.0.0.1:8500/v1/kv/netops/policy/mode >/dev/null")
    kv_after = json.loads(dexec(cs, "curl -fsS 'http://127.0.0.1:8500/v1/kv/netops/?recurse=true'").stdout)
    idx_before = {k["Key"]: k["ModifyIndex"] for k in kv_before}
    idx_after = {k["Key"]: k["ModifyIndex"] for k in kv_after}
    c5_ok = idx_after.get("netops/policy/mode", 0) > idx_before.get("netops/policy/mode", 0)
    (CAP_DIR / "consul-kv-netops.json").write_text(json.dumps(kv_after, indent=2), encoding="utf-8")
    health_snap = json.loads(dexec(cs, "curl -fsS http://127.0.0.1:8500/v1/health/service/corp-api").stdout)
    (CAP_DIR / "consul-health-snapshot.json").write_text(json.dumps(health_snap, indent=2), encoding="utf-8")
    record(5, "Consul KV NetOps policy update increments ModifyIndex cleanly", c5_ok,
           f"netops/policy/mode ModifyIndex: {idx_before.get('netops/policy/mode')} -> {idx_after.get('netops/policy/mode')}")

    # CHECK 6: Wire-level GNS3 PCAP proof on Consul-Server <-> Core-FRR link
    time.sleep(1)
    api("POST", f"/projects/{pid}/links/{dns_link}/stop_capture")
    pcap_path = CAP_DIR / "consul-dns-failover.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/consul-dns-failover.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    pcap_size = pcap_path.stat().st_size
    c6_ok = pcap_size > 4096
    record(6, "Wire-level Consul DNS & HTTP health-check PCAP captured", c6_ok,
           f"pcap_bytes={pcap_size} | health_instances={len(health_snap)}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
