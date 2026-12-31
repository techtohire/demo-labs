#!/usr/bin/env python3
"""End-to-end 6-check verification of Vegeta v12.13.0 Routed eBGP WAN SLA & Rate-Limit Lab."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-vegeta-bgp-wan-sla-rate-limit-benchmark"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def run_vegeta(cid, rate, dur="3s"):
    out = dexec(cid, f"printf 'GET http://172.16.108.20:8080/v1/health\\n' | vegeta attack -rate={rate}/s -duration={dur} -timeout=3s | vegeta report -type=json").stdout
    return json.loads(out)

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Wait for eBGP route 172.16.108.0/24 on R1-Edge
    for _ in range(10):
        rt = dexec(nodes["R1-Edge"], "ip route show 172.16.108.0/24").stdout.strip()
        if rt:
            break
        time.sleep(1.5)

    dexec(nodes["Prod-API"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/vegeta-sla.pcap; nohup tcpdump -U -i eth0 -nn -w /tmp/vegeta-sla.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: WAN-Attacker blocked at R1-Edge
    wan = dexec(nodes["WAN-Attacker"], "curl -sS --max-time 2 http://172.16.108.20:8080/v1/health", check=False)
    fw_out = dexec(nodes["R1-Edge"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (wan.returncode != 0 and drop_pkts >= 2)
    record("T1_R1_DROPS_WAN_ATTACKER_FLOOD", ok1, f"wan_rc={wan.returncode}, drop_pkts={drop_pkts}")

    # T2: Baseline routed eBGP SLA (20 req/s x 3s -> 100% 200, p99 < 40ms)
    r_base = run_vegeta(nodes["SLA-Probe"], 20, "3s")
    (CAP / "vegeta-baseline.json").write_text(json.dumps(r_base, indent=2) + "\n")
    p99_base_ms = r_base["latencies"]["99th"] / 1e6
    ok2 = (r_base["success"] >= 0.99 and r_base["status_codes"].get("200", 0) >= 55 and p99_base_ms < 40.0)
    record("T2_BASELINE_EBGP_SLA_100PCT_LOW_LATENCY", ok2, f"reqs={r_base['requests']}, codes={r_base['status_codes']}, p99_ms={p99_base_ms:.2f}")

    # T3: Inject 45ms +/- 5ms WAN latency via tc netem on R1-Edge eth1 -> Vegeta detects p95/p99 SLA breach!
    dexec(nodes["R1-Edge"], "tc qdisc replace dev eth1 root netem delay 45ms 5ms")
    time.sleep(0.5)
    r_lag = run_vegeta(nodes["SLA-Probe"], 20, "3s")
    (CAP / "vegeta-wan-latency.json").write_text(json.dumps(r_lag, indent=2) + "\n")
    p95_lag_ms = r_lag["latencies"]["95th"] / 1e6
    p99_lag_ms = r_lag["latencies"]["99th"] / 1e6
    ok3 = (r_lag["success"] >= 0.99 and p95_lag_ms >= 38.0 and p99_lag_ms >= 42.0)
    record("T3_VEGETA_DETECTS_TC_NETEM_WAN_SLA_BREACH", ok3, f"codes={r_lag['status_codes']}, p95_ms={p95_lag_ms:.2f}, p99_ms={p99_lag_ms:.2f}")

    # Remove netem before burst test
    dexec(nodes["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true", check=False)
    time.sleep(1.0)

    # T4: Burst 90 req/s x 3s -> Vegeta captures HTTP 429 rate-limit backpressure cleanly!
    r_burst = run_vegeta(nodes["SLA-Probe"], 90, "3s")
    (CAP / "vegeta-burst-429.json").write_text(json.dumps(r_burst, indent=2) + "\n")
    c200 = r_burst["status_codes"].get("200", 0)
    c429 = r_burst["status_codes"].get("429", 0)
    ok4 = (c200 >= 50 and c429 >= 30)
    record("T4_VEGETA_BURST_CAPTURES_API_RATE_LIMIT_429", ok4, f"reqs={r_burst['requests']}, status_codes={r_burst['status_codes']}")

    # T5: Post-remediation SLA recovery (wait 1.2s for bucket refill, 20 req/s x 2s -> 100% 200, p99 < 40ms)
    time.sleep(1.2)
    r_rec = run_vegeta(nodes["SLA-Probe"], 20, "2s")
    p99_rec_ms = r_rec["latencies"]["99th"] / 1e6
    ok5 = (r_rec["success"] >= 0.99 and p99_rec_ms < 40.0)
    record("T5_POST_REMEDIATION_SLA_RECOVERY", ok5, f"codes={r_rec['status_codes']}, p99_ms={p99_rec_ms:.2f}")

    # T6: Stop tcpdump and prove routed SLA-Probe traffic only, zero WAN-Attacker packets
    time.sleep(1.0)
    dexec(nodes["Prod-API"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "vegeta-sla.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-API']}:/tmp/vegeta-sla.pcap", str(pcap_dst)], check=True)
    td = dexec(nodes["Prod-API"], "tcpdump -nn -r /tmp/vegeta-sla.pcap 2>/dev/null").stdout
    probe_pkts = sum(1 for l in td.splitlines() if "10.108.10.10" in l)
    wan_pkts = sum(1 for l in td.splitlines() if "198.51.100.20" in l)
    ok6 = (pcap_dst.stat().st_size > 10000 and probe_pkts >= 200 and wan_pkts == 0)
    record("T6_PCAP_ROUTED_SLA_TRAFFIC_ONLY_ZERO_WAN", ok6, f"pcap_bytes={pcap_dst.stat().st_size}, probe_pkts={probe_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
