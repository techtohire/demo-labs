#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-nats-server-mtls-acl-telemetry-bus"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}

    results = []
    def record(name, ok, detail):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {name}: {detail}"
        print(line)
        results.append((ok, line))

    run_in(cids["Edge-FRR-FW"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/nats-tls.pcap")
    subprocess.run(["docker", "exec", "-d", cids["Edge-FRR-FW"], "tcpdump", "-U", "--immediate-mode", "-i", "eth1", "-s", "0", "-w", "/tmp/nats-tls.pcap", "tcp", "port", "4222"], check=True)
    time.sleep(1)

    # T1: Edge-FRR-FW blocks WAN-Attacker probing NATS :4222
    r1 = run_in(cids["WAN-Attacker"], "python3 -c \"import socket; socket.create_connection(('172.16.127.10', 4222), timeout=2)\"")
    fw_out = run_in(cids["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    wan_drops = 0
    for ln in fw_out.splitlines():
        if "eth3" in ln and "198.51.100.0/24" in ln and "DROP" in ln:
            wan_drops = int(ln.split()[0])
    record("T1_EDGE_FW_BLOCKS_WAN_PROBE_TO_NATS", r1.returncode != 0 and wan_drops > 0, f"wan_rc={r1.returncode}, drop_pkts={wan_drops}")

    # T2: NATS Broker rejects plaintext non-TLS client connection
    r2 = run_in(cids["Edge-Telemetry-Sensor"], "python3 /usr/local/bin/nats-tls-client.py plaintext-test")
    j2 = json.loads(r2.stdout.strip())
    t2_ok = ("\"tls_required\":true" in j2.get("info", "").lower()) and ("pong" not in j2.get("response", "").lower()) and ("+ok" not in j2.get("response", "").lower())
    record("T2_NATS_REJECTS_PLAINTEXT_REQUIRES_TLS", t2_ok, f"tls_required_advertised=True, plaintext_disconnected={not j2.get('response')}, resp={j2.get('response')!r}")

    # T3: End-to-end TLS 1.3 telemetry delivery from Sensor -> NATS -> SOC Consumer
    sub_proc = subprocess.Popen(
        ["docker", "exec", cids["SOC-Consumer"], "python3", "/usr/local/bin/nats-tls-client.py", "sub", "telemetry.netops.>", "3.5"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    ready = sub_proc.stdout.readline().strip()
    time.sleep(0.3)
    payload = "BGP_PEER_UP:AS65401:SECRET_PAYLOAD_ENCRYPTED_99"
    r3_pub = run_in(cids["Edge-Telemetry-Sensor"], f"python3 /usr/local/bin/nats-tls-client.py pub telemetry.netops.bgp {json.dumps(payload)}")
    pub_j = json.loads(r3_pub.stdout.strip())
    sub_rest, _ = sub_proc.communicate(timeout=10)
    sub_j = json.loads(sub_rest.strip())
    (CAP_DIR / "nats-tls-pubsub.json").write_text(json.dumps({"pub": pub_j, "sub": sub_j}, indent=2) + "\n")
    t3_ok = ("TLSv1.3" in pub_j.get("tls_version", "") and payload in sub_j.get("received", ""))
    record("T3_TLS13_TELEMETRY_PUBSUB_DELIVERED_TO_SOC", t3_ok, f"tls={pub_j.get('tls_version')}, cipher={pub_j.get('cipher')}, delivered={payload in sub_j.get('received', '')}")

    # T4: NATS subject RBAC blocks Sensor publishing to admin.firewall.override
    r4 = run_in(cids["Edge-Telemetry-Sensor"], "python3 /usr/local/bin/nats-tls-client.py pub admin.firewall.override 'ALLOW_ANY'")
    j4 = json.loads(r4.stdout.strip())
    (CAP_DIR / "nats-acl-violation.json").write_text(json.dumps(j4, indent=2) + "\n")
    t4_ok = "permissions violation" in j4.get("response", "").lower()
    record("T4_NATS_SUBJECT_ACL_BLOCKS_UNAUTHORIZED_PUBLISH", t4_ok, f"resp={j4.get('response')!r}")

    # T5: SOC-Consumer queries NATS HTTP monitoring endpoint :8222/varz
    r5 = run_in(cids["SOC-Consumer"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://172.16.127.10:8222/varz', timeout=5).read().decode())\"")
    varz = json.loads(r5.stdout.strip())
    (CAP_DIR / "nats-varz-metrics.json").write_text(json.dumps({k: varz.get(k) for k in ["server_name", "version", "in_msgs", "out_msgs", "total_connections", "tls_required"]}, indent=2) + "\n")
    t5_ok = varz.get("tls_required") is True and varz.get("in_msgs", 0) >= 1 and varz.get("out_msgs", 0) >= 1
    record("T5_NATS_MONITORING_VARZ_TELEMETRY_VERIFIED", t5_ok, f"ver={varz.get('version')}, in_msgs={varz.get('in_msgs')}, out_msgs={varz.get('out_msgs')}, total_conns={varz.get('total_connections')}")

    # T6: PCAP proves encrypted TLS on the wire (zero plaintext payload leak & zero WAN pkts)
    time.sleep(1)
    run_in(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "nats-tls13-bus.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/nats-tls.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    raw_pcap = pcap_local.read_bytes() if pcap_local.exists() else b""
    plaintext_leak = b"SECRET_PAYLOAD_ENCRYPTED_99" in raw_pcap
    tcp_sum = run_in(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/nats-tls.pcap 2>/dev/null || true").stdout
    sens_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.127.10.10" in ln)
    soc_pkts = sum(1 for ln in tcp_sum.splitlines() if "172.16.128.20" in ln)
    wan_pkts = sum(1 for ln in tcp_sum.splitlines() if "198.51.100.20" in ln)
    record("T6_PCAP_TLS13_ENCRYPTED_ZERO_PLAINTEXT_AND_ZERO_WAN", pcap_bytes > 5000 and sens_pkts >= 10 and soc_pkts >= 10 and wan_pkts == 0 and (not plaintext_leak), f"pcap_bytes={pcap_bytes}, sens_pkts={sens_pkts}, soc_pkts={soc_pkts}, wan_pkts={wan_pkts}, plaintext_leak={plaintext_leak}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
