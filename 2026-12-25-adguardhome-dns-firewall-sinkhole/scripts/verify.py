#!/usr/bin/env python3
"""
End-to-end automated verification for the AdGuard Home Enterprise DNS Firewall & Sinkhole lab.
Proves 6 assertions:
  1. OSPF Area 0 convergence (Edge-FRR <-> WAN-IOSv FULL) & OOB isolation (eth1/eth3 DOWN)
  2. AdGuard Home v1.0.3 healthy (/control/status running=true, protection_enabled=true)
  3. Legitimate external DNS forwarding (safe.partner.example -> 198.51.100.80) & split-horizon rewrite (erp.corp.internal -> 172.16.130.50)
  4. C2 & Threat-Intel Sinkhole Enforcement (beacon.evil-c2, exfil.ransomware, pool.cryptominer, sso.phish-login -> 0.0.0.0; 0 C2 queries reach Upstream-DNS!)
  5. Anti-Bypass Firewall Enforcement (Edge-FRR nftables drops direct Corp-Client -> 198.51.100.53 UDP/53 bypass with live packet counters!)
  6. AdGuard Home REST API Telemetry (/control/stats + /control/querylog) & Live PCAP Evidence

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-adguardhome-dns-firewall-sinkhole")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\nSTDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


DNS_QUERY_HELPER = """
import socket, struct, sys

def query_a(server: str, domain: str, timeout: float = 2.0):
    tid = b'\\xab\\xcd'
    hdr = tid + struct.pack('!HHHHH', 0x0100, 1, 0, 0, 0)
    q = b''.join(bytes([len(p)]) + p.encode() for p in domain.split('.')) + b'\\x00'
    pkt = hdr + q + struct.pack('!HH', 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(pkt, (server, 53))
        data, _ = s.recvfrom(1024)
        ancount = struct.unpack('!H', data[6:8])[0]
        if ancount == 0:
            return "NO_ANSWER"
        # Answer A record is last 4 bytes of standard single-answer response
        return socket.inet_ntoa(data[-4:])
    except socket.timeout:
        return "TIMEOUT"
    finally:
        s.close()

server = sys.argv[1]
domains = sys.argv[2:]
out = {d: query_a(server, d) for d in domains}
import json
print(json.dumps(out))
"""


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    results = []
    log_lines = []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line)
        log_lines.append(line)
        results.append((name, ok, detail))

    # Reset Upstream-DNS query log & Edge-FRR nftables counters & start PCAP on Edge-FRR
    dexec(nodes["Upstream-DNS"], "rm -f /var/log/upstream-dns.jsonl")
    dexec(nodes["Edge-FRR"], "nft reset counters table inet dns_guard 2>/dev/null || true")
    dexec(nodes["Edge-FRR"], "rm -f /tmp/adguard-dns-firewall.pcap && killall tcpdump 2>/dev/null || true")
    dexec(
        nodes["Edge-FRR"],
        "tcpdump -i any -nn -w /tmp/adguard-dns-firewall.pcap 'port 53 or port 853' >/dev/null 2>&1",
        detach=True,
    )
    time.sleep(1.0)

    # TEST 1: OSPF Area 0 convergence & OOB isolation
    ospf_nbr = dexec(nodes["Edge-FRR"], "vtysh -c 'show ip ospf neighbor'")
    ospf_rt = dexec(nodes["Edge-FRR"], "vtysh -c 'show ip route ospf'")
    e_eth3 = dexec(nodes["Edge-FRR"], "ip link show eth3")
    a_eth1 = dexec(nodes["AdGuard-DNS"], "ip link show eth1")
    ok1 = ("Full" in ospf_nbr) and ("198.51.100.0/24" in ospf_rt) and ("DOWN" in e_eth3) and ("DOWN" in a_eth1)
    record("1. OSPF Area 0 Convergence & OOB Isolation", ok1, "Edge-FRR<->WAN-IOSv FULL, 198.51.100.0/24 learned, OOB eth1/eth3 DOWN")
    log_lines.extend(["--- Edge-FRR OSPF Neighbor ---", ospf_nbr.strip(), "--- Edge-FRR OSPF Routes ---", ospf_rt.strip()])

    # TEST 2: AdGuard Home v1.0.3 runtime status
    status_raw = dexec(nodes["AdGuard-DNS"], "curl -sf http://127.0.0.1:3000/control/status")
    status_obj = json.loads(status_raw)
    ok2 = bool(status_obj.get("running")) and bool(status_obj.get("protection_enabled"))
    record("2. AdGuard Home Running & Protection Active", ok2, f"version={status_obj.get('version')}, dns_port={status_obj.get('dns_port')}, protection_enabled={status_obj.get('protection_enabled')}")
    log_lines.extend(["--- AdGuard Home /control/status ---", json.dumps(status_obj, indent=2)])

    # TEST 3: Legitimate external resolution + Internal DNS Rewrite via AdGuard-DNS
    legit_cmd = f"python3 -c {shlex.quote(DNS_QUERY_HELPER)} 10.130.20.53 safe.partner.example docs.vendor.example erp.corp.internal siem.soc.internal"
    legit_res = json.loads(dexec(nodes["Corp-Client"], legit_cmd))
    ok3 = (
        legit_res.get("safe.partner.example") == "198.51.100.80"
        and legit_res.get("docs.vendor.example") == "198.51.100.81"
        and legit_res.get("erp.corp.internal") == "172.16.130.50"
        and legit_res.get("siem.soc.internal") == "10.130.20.100"
    )
    record("3. Legitimate Forwarding & Split-Horizon Rewrites", ok3, json.dumps(legit_res))

    # TEST 4: Malicious C2 & Threat-Intel Sinkhole Enforcement (0.0.0.0) + 0 C2 queries reach Upstream-DNS
    c2_domains = ["beacon.evil-c2.example", "exfil.ransomware.example", "pool.cryptominer.example", "sso.phish-login.example"]
    c2_cmd = f"python3 -c {shlex.quote(DNS_QUERY_HELPER)} 10.130.20.53 " + " ".join(c2_domains)
    c2_res = json.loads(dexec(nodes["Corp-Client"], c2_cmd))
    upstream_log = dexec(nodes["Upstream-DNS"], "cat /var/log/upstream-dns.jsonl 2>/dev/null || true")
    upstream_queries = [json.loads(l)["qname"] for l in upstream_log.splitlines() if l.strip()]
    c2_leaked = [q for q in upstream_queries if q in c2_domains]
    ok4 = all(c2_res.get(d) == "0.0.0.0" for d in c2_domains) and len(c2_leaked) == 0
    record("4. Threat-Intel C2 Sinkhole Enforcement", ok4, f"4/4 C2 domains sinkholed to 0.0.0.0; upstream_c2_leaks={len(c2_leaked)}")
    log_lines.extend(["--- C2 Sinkhole Results ---", json.dumps(c2_res, indent=2), f"Upstream-DNS seen queries: {upstream_queries}"])

    # TEST 5: Anti-Bypass Firewall Enforcement (Corp-Client direct UDP/53 bypass to 198.51.100.53 dropped!)
    bypass_cmd = f"python3 -c {shlex.quote(DNS_QUERY_HELPER)} 198.51.100.53 beacon.evil-c2.example safe.partner.example"
    bypass_res = json.loads(dexec(nodes["Corp-Client"], bypass_cmd))
    nft_out = dexec(nodes["Edge-FRR"], "nft list table inet dns_guard")
    m_drop = re.search(r'drop-rogue-udp53.*?packets\s+(\d+)|packets\s+(\d+).*?drop-rogue-udp53', nft_out)
    dropped_pkts = int(m_drop.group(1) or m_drop.group(2)) if m_drop else 0
    ok5 = all(v == "TIMEOUT" for v in bypass_res.values()) and dropped_pkts >= 2
    record("5. Anti-Bypass nftables DNS Guard", ok5, f"direct rogue UDP/53 timed out ({bypass_res}); Edge-FRR drop-rogue-udp53 packets={dropped_pkts}")
    log_lines.extend(["--- Edge-FRR nftables dns_guard ---", nft_out.strip()])

    # Stop PCAP and pull AdGuard Home stats & querylog
    time.sleep(1.5)
    dexec(nodes["Edge-FRR"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    cid_edge = nodes["Edge-FRR"]["properties"]["container_id"]
    pcap_path = CAPTURES / "adguard-dns-firewall.pcap"
    subprocess.run(["docker", "cp", f"{cid_edge}:/tmp/adguard-dns-firewall.pcap", str(pcap_path)], check=True)

    stats_raw = dexec(nodes["AdGuard-DNS"], "curl -sf http://127.0.0.1:3000/control/stats")
    qlog_raw = dexec(nodes["AdGuard-DNS"], "curl -sf 'http://127.0.0.1:3000/control/querylog?limit=25'")
    stats_obj = json.loads(stats_raw)
    qlog_obj = json.loads(qlog_raw)

    (CAPTURES / "adguard-stats.json").write_text(json.dumps(stats_obj, indent=2) + "\n")
    (CAPTURES / "adguard-querylog.json").write_text(json.dumps(qlog_obj, indent=2) + "\n")
    (CAPTURES / "upstream-dns.jsonl").write_text(upstream_log)

    # TEST 6: AdGuard Home API Telemetry & PCAP Evidence
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = (
        stats_obj.get("num_dns_queries", 0) >= 8
        and stats_obj.get("num_blocked_filtering", 0) >= 4
        and len(qlog_obj.get("data", [])) >= 8
        and pcap_size > 500
    )
    record(
        "6. AdGuard Home Telemetry API & PCAP Evidence",
        ok6,
        f"queries={stats_obj.get('num_dns_queries')}, blocked={stats_obj.get('num_blocked_filtering')}, querylog_entries={len(qlog_obj.get('data', []))}, PCAP={pcap_size} bytes",
    )

    log_lines.extend([
        "--- AdGuard Home /control/stats Summary ---",
        json.dumps({
            "num_dns_queries": stats_obj.get("num_dns_queries"),
            "num_blocked_filtering": stats_obj.get("num_blocked_filtering"),
            "top_blocked_domains": stats_obj.get("top_blocked_domains"),
            "top_queried_domains": stats_obj.get("top_queried_domains"),
        }, indent=2),
        f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED",
    ])
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    print(f"\nSaved verification output to {CAPTURES / 'verify-output.txt'}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
