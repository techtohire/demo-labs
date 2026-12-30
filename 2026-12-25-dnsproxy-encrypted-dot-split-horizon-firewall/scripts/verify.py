#!/usr/bin/env python3
"""End-to-end 6-check verification of AdguardTeam/dnsproxy v0.87.1 Encrypted DoT & Split-Horizon Firewall."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-dnsproxy-encrypted-dot-split-horizon-firewall"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Start full-snaplen packet-buffered capture on Upstream-DoT-Resolver eth0
    dexec(nodes["Upstream-DoT-Resolver"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/dnsproxy-dot.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/dnsproxy-dot.pcap 'port 853 or port 53' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: Edge-FRR-FW blocks direct plaintext UDP/53 bypass from Corp-Client to WAN
    bypass = dexec(nodes["Corp-Client"], "dig +tries=2 +time=1 @198.51.100.20 app.wan.example A", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_DROPS_DIRECT_PLAINTEXT_DNS_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: External domain upgraded to encrypted DoT :853 across Edge-FRR-FW
    d2 = dexec(nodes["Corp-Client"], "dig +short @172.16.107.10 app.wan.example A").stdout.strip()
    ok2 = (d2 == "198.51.100.77")
    record("T2_EXTERNAL_QUERY_UPGRADED_TO_ENCRYPTED_DOT_853", ok2, f"app.wan.example -> {d2}")

    # T3: Split-horizon corp.internal resolved locally without touching WAN DoT
    d3 = dexec(nodes["Corp-Client"], "dig +short @172.16.107.10 bgp-core.corp.internal A").stdout.strip()
    ok3 = (d3 == "10.107.99.1")
    record("T3_SPLIT_HORIZON_CORP_INTERNAL_LOCAL_ONLY", ok3, f"bgp-core.corp.internal -> {d3}")

    # T4: DNS cache verification (TTL decrements on cached second hit)
    time.sleep(2.0)
    full_cached = dexec(nodes["Corp-Client"], "dig +noall +answer @172.16.107.10 app.wan.example A").stdout.strip()
    m_ttl = re.search(r"app\.wan\.example\.\s+(\d+)\s+IN\s+A\s+198\.51\.100\.77", full_cached)
    ttl = int(m_ttl.group(1)) if m_ttl else 999
    ok4 = (m_ttl is not None and ttl < 120)
    record("T4_DNSPROXY_CACHE_SERVED_DECREMENTED_TTL", ok4, f"cached_answer='{full_cached}', ttl={ttl}")

    # T5: --refuse-any blocks DNS ANY amplification probes
    any_out = dexec(nodes["Corp-Client"], "dig @172.16.107.10 app.wan.example ANY").stdout
    (CAP / "dig-refuse-any.txt").write_text(any_out)
    ok5 = ("status: NOTIMP" in any_out or "status: REFUSED" in any_out)
    record("T5_REFUSE_ANY_BLOCKS_AMPLIFICATION", ok5, f"status_line={[l.strip() for l in any_out.splitlines() if 'status:' in l][:1]}")

    # T6: Stop tcpdump and prove WAN wire has ONLY encrypted :853 from DNSProxy-Edge, ZERO :53, ZERO internal leak
    time.sleep(1.0)
    dexec(nodes["Upstream-DoT-Resolver"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "dnsproxy-dot.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Upstream-DoT-Resolver']}:/tmp/dnsproxy-dot.pcap", str(pcap_dst)], check=True)
    raw = pcap_dst.read_bytes()
    td = dexec(nodes["Upstream-DoT-Resolver"], "tcpdump -nn -r /tmp/dnsproxy-dot.pcap 2>/dev/null").stdout
    dot853_pkts = sum(1 for l in td.splitlines() if ".853" in l and "172.16.107.10" in l)
    plain53_pkts = sum(1 for l in td.splitlines() if ".53:" in l or ".53 >" in l)
    corp_leak = (b"bgp-core" in raw or b"corp" in raw and b"internal" in raw)
    direct_cli = sum(1 for l in td.splitlines() if "10.107.10.10" in l)
    ok6 = (len(raw) > 1000 and dot853_pkts >= 6 and plain53_pkts == 0 and direct_cli == 0 and not corp_leak)
    record("T6_WAN_PCAP_ENCRYPTED_DOT_ONLY_ZERO_LEAKS", ok6, f"pcap_bytes={len(raw)}, dot853_pkts={dot853_pkts}, plain53_pkts={plain53_pkts}, direct_cli={direct_cli}, corp_leak={corp_leak}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
