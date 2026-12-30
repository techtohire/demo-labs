#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-k6-ebgp-slo-threshold-gate-monitoring"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def run_k6(cli_cid, target_url, out_json):
    r = subprocess.run([
        "docker", "exec", cli_cid, "/usr/local/bin/k6", "run",
        "--quiet", "--no-color", "--no-usage-report",
        "-e", f"TARGET_URL={target_url}",
        "--summary-export", out_json,
        "/opt/slo-check.js"
    ], capture_output=True, text=True)
    raw = run_in(cli_cid, f"cat {out_json}").stdout
    return r.returncode, json.loads(raw)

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

    run_in(cids["R2-Core"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/k6-app.pcap")
    subprocess.run(["docker", "exec", "-d", cids["R2-Core"], "tcpdump", "-U", "--immediate-mode", "-i", "eth1", "-s", "0", "-w", "/tmp/k6-app.pcap", "tcp", "port", "8080"], check=True)
    time.sleep(1)

    # T1: R1-Edge drops WAN-Flood
    r1 = run_in(cids["WAN-Flood"], "python3 -c \"import urllib.request; urllib.request.urlopen('http://172.16.133.20:8080/health', timeout=2)\"")
    fw_out = run_in(cids["R1-Edge"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    wan_drops = 0
    for ln in fw_out.splitlines():
        if "198.51.100.0/24" in ln and "172.16.133.0/24" in ln and "DROP" in ln:
            wan_drops = int(ln.split()[0])
    record("T1_R1_DROPS_WAN_FLOOD", r1.returncode != 0 and wan_drops > 0, f"wan_rc={r1.returncode}, drop_pkts={wan_drops}")

    # T2: Baseline k6 SLO gate passes (exit 0, p95 < 35ms, fail rate 0%)
    run_in(cids["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true")
    rc2, s2 = run_k6(cids["NetOps-K6-Runner"], "http://172.16.133.20:8080/health", "/tmp/k6-base.json")
    (CAP_DIR / "k6-baseline-pass.json").write_text(json.dumps(s2, indent=2) + "\n")
    p95_2 = s2["metrics"]["http_req_duration"]["p(95)"]
    fr2 = s2["metrics"]["http_req_failed"]["value"]
    record("T2_K6_BASELINE_SLO_GATE_PASSES", rc2 == 0 and p95_2 < 35.0 and fr2 == 0.0, f"rc={rc2}, p95_ms={p95_2:.2f}, fail_rate={fr2:.3f}")

    # T3: Inject 55ms WAN latency via tc netem -> k6 exits 99 (SLO breach!)
    run_in(cids["R1-Edge"], "tc qdisc replace dev eth1 root netem delay 55ms 5ms")
    rc3, s3 = run_k6(cids["NetOps-K6-Runner"], "http://172.16.133.20:8080/health", "/tmp/k6-netem.json")
    (CAP_DIR / "k6-netem-breach.json").write_text(json.dumps(s3, indent=2) + "\n")
    p95_3 = s3["metrics"]["http_req_duration"]["p(95)"]
    record("T3_K6_CATCHES_55MS_NETEM_LATENCY_BREACH_EXIT_99", rc3 == 99 and p95_3 >= 50.0, f"rc={rc3}, p95_ms={p95_3:.2f}")

    # T4: Remove netem & test /fault endpoint (25% HTTP 503) -> k6 exits 99 catching error-rate SLO breach!
    run_in(cids["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true")
    rc4, s4 = run_k6(cids["NetOps-K6-Runner"], "http://172.16.133.20:8080/fault", "/tmp/k6-fault.json")
    (CAP_DIR / "k6-fault-503-breach.json").write_text(json.dumps(s4, indent=2) + "\n")
    fr4 = s4["metrics"]["http_req_failed"]["value"]
    record("T4_K6_CATCHES_503_ERROR_BUDGET_BREACH_EXIT_99", rc4 == 99 and fr4 >= 0.15, f"rc={rc4}, fail_rate={fr4:.3f}")

    # T5: Recovery check back on /health -> k6 exits 0
    rc5, s5 = run_k6(cids["NetOps-K6-Runner"], "http://172.16.133.20:8080/health", "/tmp/k6-rec.json")
    p95_5 = s5["metrics"]["http_req_duration"]["p(95)"]
    fr5 = s5["metrics"]["http_req_failed"]["value"]
    record("T5_K6_RECOVERY_SLO_RESTORED_EXIT_0", rc5 == 0 and p95_5 < 35.0 and fr5 == 0.0, f"rc={rc5}, p95_ms={p95_5:.2f}, fail_rate={fr5:.3f}")

    # T6: PCAP proves routed k6 traffic only, zero WAN packets
    time.sleep(1)
    run_in(cids["R2-Core"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "k6-ebgp-slo.pcap"
    subprocess.run(["docker", "cp", f"{cids['R2-Core']}:/tmp/k6-app.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["R2-Core"], "tcpdump -nn -r /tmp/k6-app.pcap 2>/dev/null || true").stdout
    cli_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.133.10.10" in ln)
    wan_pkts = sum(1 for ln in tcp_sum.splitlines() if "198.51.100.20" in ln)
    record("T6_PCAP_ROUTED_K6_ONLY_ZERO_WAN", pcap_bytes > 5000 and cli_pkts >= 100 and wan_pkts == 0, f"pcap_bytes={pcap_bytes}, cli_pkts={cli_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
