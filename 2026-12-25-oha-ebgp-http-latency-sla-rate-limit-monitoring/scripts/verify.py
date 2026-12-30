#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-oha-ebgp-http-latency-sla-rate-limit-monitoring"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def run_oha(cli_cid, qps, dur="2s"):
    r = subprocess.run([
        "docker", "exec", cli_cid, "/usr/local/bin/oha",
        "--output-format", "json", "--no-tui", "-z", dur, "-q", str(qps), "-c", "8",
        "http://172.16.121.20:8080/health"
    ], capture_output=True, text=True)
    return json.loads(r.stdout)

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

    # Start unbuffered tcpdump on R2-Core eth1 (App Segment)
    run_in(cids["R2-Core"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/oha-app.pcap")
    subprocess.run(["docker", "exec", "-d", cids["R2-Core"], "tcpdump", "-U", "-i", "eth1", "-s", "0", "-w", "/tmp/oha-app.pcap", "tcp", "port", "8080"], check=True)
    time.sleep(1)

    # T1: R1-Edge drops WAN-Attacker HTTP probe
    r1 = run_in(cids["WAN-Attacker"], "python3 -c \"import urllib.request; urllib.request.urlopen('http://172.16.121.20:8080/health', timeout=2)\"")
    fw_out = run_in(cids["R1-Edge"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    wan_drops = 0
    for ln in fw_out.splitlines():
        if "198.51.100.0/24" in ln and "172.16.121.0/24" in ln and "DROP" in ln:
            wan_drops = int(ln.split()[0])
    record("T1_R1_DROPS_WAN_HTTP_FLOOD", r1.returncode != 0 and wan_drops > 0, f"wan_rc={r1.returncode}, drop_pkts={wan_drops}")

    # T2: Baseline oha HTTP SLA across AS 65341 <-> AS 65342
    run_in(cids["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true")
    base = run_oha(cids["NetOps-Oha-Probe"], qps=20, dur="2s")
    (CAP_DIR / "oha-baseline.json").write_text(json.dumps(base, indent=2) + "\n")
    p99_base_ms = base["latencyPercentiles"]["p99"] * 1000.0
    s200_base = base["statusCodeDistribution"].get("200", 0)
    record("T2_OHA_BASELINE_EBGP_HTTP_SLA", s200_base >= 30 and p99_base_ms < 25.0, f"200_ok={s200_base}, p99_ms={p99_base_ms:.2f}")

    # T3: Inject 45ms WAN netem latency on R1-Edge eth1 -> oha detects SLA breach
    run_in(cids["R1-Edge"], "tc qdisc replace dev eth1 root netem delay 45ms 5ms")
    imp = run_oha(cids["NetOps-Oha-Probe"], qps=20, dur="2s")
    (CAP_DIR / "oha-netem-breach.json").write_text(json.dumps(imp, indent=2) + "\n")
    p95_imp_ms = imp["latencyPercentiles"]["p95"] * 1000.0
    p99_imp_ms = imp["latencyPercentiles"]["p99"] * 1000.0
    record("T3_OHA_DETECTS_45MS_WAN_NETEM_BREACH", p95_imp_ms >= 42.0 and p99_imp_ms >= 45.0, f"p95_ms={p95_imp_ms:.2f}, p99_ms={p99_imp_ms:.2f}")

    # T4: Remove netem & fire 95 req/s burst -> oha detects HTTP 429 rate limiting
    run_in(cids["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true")
    time.sleep(1)
    burst = run_oha(cids["NetOps-Oha-Probe"], qps=95, dur="2s")
    (CAP_DIR / "oha-burst-429.json").write_text(json.dumps(burst, indent=2) + "\n")
    b200 = burst["statusCodeDistribution"].get("200", 0)
    b429 = burst["statusCodeDistribution"].get("429", 0)
    record("T4_OHA_BURST_DETECTS_HTTP_429_RATE_LIMIT", b200 >= 40 and b429 >= 20, f"200_ok={b200}, 429_limited={b429}")

    # T5: Steady-state recovery at 20 req/s restores SLA (<25ms, 100% 200)
    time.sleep(1.5)
    rec = run_oha(cids["NetOps-Oha-Probe"], qps=20, dur="2s")
    p99_rec_ms = rec["latencyPercentiles"]["p99"] * 1000.0
    r200 = rec["statusCodeDistribution"].get("200", 0)
    r429 = rec["statusCodeDistribution"].get("429", 0)
    record("T5_RECOVERY_RESTORES_LOW_LATENCY_SLA", r200 >= 30 and r429 == 0 and p99_rec_ms < 25.0, f"200_ok={r200}, 429={r429}, p99_ms={p99_rec_ms:.2f}")

    # T6: PCAP proves routed oha traffic only, zero WAN attacker packets
    run_in(cids["R2-Core"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "oha-ebgp-sla.pcap"
    subprocess.run(["docker", "cp", f"{cids['R2-Core']}:/tmp/oha-app.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["R2-Core"], "tcpdump -nn -r /tmp/oha-app.pcap 2>/dev/null || true").stdout
    cli_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.121.10.10" in ln)
    wan_pkts = sum(1 for ln in tcp_sum.splitlines() if "198.51.100.20" in ln)
    record("T6_PCAP_ROUTED_OHA_ONLY_ZERO_WAN", pcap_bytes > 5000 and cli_pkts >= 100 and wan_pkts == 0, f"pcap_bytes={pcap_bytes}, cli_pkts={cli_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
