#!/usr/bin/env python3
"""End-to-end 6-check verification of Fortio v1.77.0 Routed eBGP HTTP + gRPC Latency Monitoring."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-fortio-grpc-http-mesh-latency-monitoring"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def pct_ms(rep, p):
    for item in rep.get("DurationHistogram", {}).get("Percentiles", []):
        if abs(item["Percentile"] - p) < 0.01:
            return item["Value"] * 1000.0
    return -1.0

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    for _ in range(10):
        if dexec(nodes["R1-Edge"], "ip route show 172.16.112.0/24").stdout.strip():
            break
        time.sleep(1.5)

    dexec(nodes["Prod-Fortio-Echo"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/fortio-mesh.pcap; nohup tcpdump -U -i eth0 -nn -w /tmp/fortio-mesh.pcap 'tcp port 8080 or tcp port 8079' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: WAN-Scanner blocked at R1-Edge
    wan = dexec(nodes["WAN-Scanner"], "curl -sS --max-time 2 http://172.16.112.20:8080/echo", check=False)
    fw_out = dexec(nodes["R1-Edge"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (wan.returncode != 0 and drop_pkts >= 2)
    record("T1_R1_DROPS_WAN_SCANNER_PROBES", ok1, f"wan_rc={wan.returncode}, drop_pkts={drop_pkts}")

    # T2: Baseline HTTP/1.1 load histogram across FRR eBGP
    dexec(nodes["NetOps-Fortio-Prober"], "fortio load -qps 30 -t 3s -c 4 -json /tmp/http-base.json http://172.16.112.20:8080/echo >/dev/null 2>&1")
    h_base = json.loads(dexec(nodes["NetOps-Fortio-Prober"], "cat /tmp/http-base.json").stdout)
    (CAP / "fortio-http-baseline.json").write_text(json.dumps(h_base, indent=2) + "\n")
    p99_base = pct_ms(h_base, 99)
    ok2 = (h_base.get("RetCodes", {}).get("200", 0) >= 80 and 0 < p99_base < 25.0)
    record("T2_FORTIO_HTTP_BASELINE_EBGP_HISTOGRAM", ok2, f"codes={h_base.get('RetCodes')}, p99_ms={p99_base:.2f}")

    # T3: Native gRPC Ping load histogram over TCP :8079 across FRR eBGP
    dexec(nodes["NetOps-Fortio-Prober"], "fortio load -grpc -ping -qps 30 -t 3s -c 4 -json /tmp/grpc-base.json 172.16.112.20:8079 >/dev/null 2>&1")
    g_base = json.loads(dexec(nodes["NetOps-Fortio-Prober"], "cat /tmp/grpc-base.json").stdout)
    (CAP / "fortio-grpc-baseline.json").write_text(json.dumps(g_base, indent=2) + "\n")
    p99_grpc = pct_ms(g_base, 99)
    ok3 = (g_base.get("RetCodes", {}).get("SERVING", 0) >= 80 and 0 < p99_grpc < 25.0)
    record("T3_FORTIO_GRPC_PING_BASELINE_HISTOGRAM", ok3, f"codes={g_base.get('RetCodes')}, p99_ms={p99_grpc:.2f}")

    # T4: Inject 50ms +/- 5ms tc netem latency on R1-Edge eth1 -> gRPC p90/p99 jumps >= 48ms!
    dexec(nodes["R1-Edge"], "tc qdisc replace dev eth1 root netem delay 50ms 5ms")
    time.sleep(0.5)
    dexec(nodes["NetOps-Fortio-Prober"], "fortio load -grpc -ping -qps 20 -t 3s -c 4 -json /tmp/grpc-lag.json 172.16.112.20:8079 >/dev/null 2>&1")
    g_lag = json.loads(dexec(nodes["NetOps-Fortio-Prober"], "cat /tmp/grpc-lag.json").stdout)
    (CAP / "fortio-grpc-wan-latency.json").write_text(json.dumps(g_lag, indent=2) + "\n")
    p90_lag = pct_ms(g_lag, 90)
    p99_lag = pct_ms(g_lag, 99)
    ok4 = (g_lag.get("RetCodes", {}).get("SERVING", 0) >= 50 and p90_lag >= 45.0 and p99_lag >= 48.0)
    record("T4_FORTIO_GRPC_DETECTS_WAN_LATENCY_SPIKE", ok4, f"codes={g_lag.get('RetCodes')}, p90_ms={p90_lag:.2f}, p99_ms={p99_lag:.2f}")

    # T5: Remove tc netem & verify recovery + Fortio server-side fault injection (?status=503:20)
    dexec(nodes["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true", check=False)
    time.sleep(0.5)
    dexec(nodes["NetOps-Fortio-Prober"], "fortio load -qps 30 -t 2s -c 4 -json /tmp/http-fault.json 'http://172.16.112.20:8080/echo?status=503:25' >/dev/null 2>&1")
    h_fault = json.loads(dexec(nodes["NetOps-Fortio-Prober"], "cat /tmp/http-fault.json").stdout)
    c200 = h_fault.get("RetCodes", {}).get("200", 0)
    c503 = h_fault.get("RetCodes", {}).get("503", 0)
    p99_rec = pct_ms(h_fault, 99)
    ok5 = (c200 >= 25 and c503 >= 5 and p99_rec < 25.0)
    record("T5_RECOVERY_AND_HTTP_503_FAULT_INJECTION_HISTOGRAM", ok5, f"codes={h_fault.get('RetCodes')}, p99_ms={p99_rec:.2f}")

    # T6: Stop tcpdump & verify both HTTP (:8080) and gRPC (:8079) packets on wire, ZERO WAN-Scanner packets
    time.sleep(1.0)
    dexec(nodes["Prod-Fortio-Echo"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "fortio-mesh.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-Fortio-Echo']}:/tmp/fortio-mesh.pcap", str(pcap_dst)], check=True)
    td = dexec(nodes["Prod-Fortio-Echo"], "tcpdump -nn -r /tmp/fortio-mesh.pcap 2>/dev/null").stdout
    http_pkts = sum(1 for l in td.splitlines() if ".8080" in l and "10.112.10.10" in l)
    grpc_pkts = sum(1 for l in td.splitlines() if ".8079" in l and "10.112.10.10" in l)
    wan_pkts = sum(1 for l in td.splitlines() if "198.51.100.20" in l)
    ok6 = (pcap_dst.stat().st_size > 10000 and http_pkts >= 100 and grpc_pkts >= 100 and wan_pkts == 0)
    record("T6_PCAP_HTTP_AND_GRPC_MESH_ONLY_ZERO_WAN", ok6, f"pcap_bytes={pcap_dst.stat().st_size}, http_pkts={http_pkts}, grpc_pkts={grpc_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
