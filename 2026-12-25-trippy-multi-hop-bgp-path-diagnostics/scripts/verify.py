#!/usr/bin/env python3
"""End-to-end 6-check verification of Trippy 0.13.0 Multi-Hop eBGP Path Monitoring Lab."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-trippy-multi-hop-bgp-path-diagnostics"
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

    # Start live wire capture on R2-Core-FRR eth0 (transit link)
    dexec(nodes["R2-Core-FRR"], "pkill -x tcpdump 2>/dev/null || true; rm -f /tmp/trippy-bgp-path.pcap; nohup tcpdump -i eth0 -nn -w /tmp/trippy-bgp-path.pcap 'icmp or tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1)

    # T1: eBGP Established + WAN-Scanner blocked by R1 iptables-nft
    r1_bgp_raw = dexec(nodes["R1-Access-FRR"], "vtysh -c 'show ip bgp summary json'").stdout
    r1_bgp = json.loads(r1_bgp_raw[r1_bgp_raw.find("{"):])
    r2_bgp_raw = dexec(nodes["R2-Core-FRR"], "vtysh -c 'show ip bgp summary json'").stdout
    r2_bgp = json.loads(r2_bgp_raw[r2_bgp_raw.find("{"):])
    p1 = r1_bgp["ipv4Unicast"]["peers"]["10.91.12.2"]
    p2 = r2_bgp["ipv4Unicast"]["peers"]["10.91.12.1"]
    wan_ping = dexec(nodes["WAN-Scanner"], "ping -c 2 -W 1 10.91.20.20", check=False)
    wan_http = dexec(nodes["WAN-Scanner"], "curl -sS --max-time 2 http://10.91.20.20:8080/", check=False)
    fw_out = dexec(nodes["R1-Access-FRR"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*192\.0\.2\.0/24", fw_out, re.M))
    ok1 = (p1.get("state") == "Established" and p1.get("pfxRcd", 0) >= 1 and p2.get("state") == "Established" and p2.get("pfxRcd", 0) >= 1 and wan_ping.returncode != 0 and wan_http.returncode != 0 and drop_pkts >= 2)
    record("T1_EBGP_ESTABLISHED_AND_WAN_BLOCKED", ok1, f"r1_state={p1.get('state')}, r1_pfx={p1.get('pfxRcd')}, r2_state={p2.get('state')}, wan_ping_rc={wan_ping.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: Trippy 0.13.0 ICMP baseline healthy 3-hop path
    base = json.loads(dexec(nodes["NetMon-Trippy-Probe"], "python3 /usr/local/bin/trippy_slo_audit.py --target 10.91.20.20 --proto icmp --cycles 12").stdout)
    (CAP / "trippy-baseline.json").write_text(json.dumps(base, indent=2) + "\n")
    hop_ips = [h["ips"][0] if h["ips"] else None for h in base["hops"]]
    max_base_avg = max(h["avg_ms"] for h in base["hops"]) if base["hops"] else 999
    max_base_loss = max(h["loss_pct"] for h in base["hops"]) if base["hops"] else 100
    ok2 = (hop_ips == ["10.91.10.1", "10.91.12.2", "10.91.20.20"] and base["slo_status"] == "HEALTHY" and max_base_avg < 15.0 and max_base_loss == 0.0)
    record("T2_TRIPPY_BASELINE_HEALTHY_3_HOPS", ok2, f"hops={hop_ips}, max_avg_ms={max_base_avg:.2f}, max_loss_pct={max_base_loss:.1f}, slo={base['slo_status']}")

    # T3: Inject live tc netem transit degradation on R2-Core-FRR eth0 & catch with Trippy!
    dexec(nodes["R2-Core-FRR"], "tc qdisc replace dev eth0 root netem delay 55ms 5ms loss 25%")
    time.sleep(0.5)
    deg = json.loads(dexec(nodes["NetMon-Trippy-Probe"], "python3 /usr/local/bin/trippy_slo_audit.py --target 10.91.20.20 --proto icmp --cycles 20").stdout)
    (CAP / "trippy-degraded.json").write_text(json.dumps(deg, indent=2) + "\n")
    h1_avg = deg["hops"][0]["avg_ms"] if len(deg["hops"]) >= 1 else 999
    h2_avg = deg["hops"][1]["avg_ms"] if len(deg["hops"]) >= 2 else 0
    h3_avg = deg["hops"][2]["avg_ms"] if len(deg["hops"]) >= 3 else 0
    h3_loss = deg["hops"][2]["loss_pct"] if len(deg["hops"]) >= 3 else 0
    ok3 = (deg["slo_status"] == "BREACHED" and h1_avg < 15.0 and h2_avg >= 40.0 and h3_avg >= 40.0 and (h3_loss > 0.0 or deg["hops"][1]["loss_pct"] > 0.0))
    record("T3_TRIPPY_DETECTS_DEGRADED_TRANSIT_HOP", ok3, f"h1_avg={h1_avg:.2f}ms, h2_avg={h2_avg:.2f}ms, h3_avg={h3_avg:.2f}ms, h3_loss={h3_loss:.1f}%, slo={deg['slo_status']}")

    # T4: Remove impairment & run Trippy TCP SYN trace to App-Target-Server:8080
    dexec(nodes["R2-Core-FRR"], "tc qdisc del dev eth0 root")
    time.sleep(0.5)
    tcp_res = json.loads(dexec(nodes["NetMon-Trippy-Probe"], "python3 /usr/local/bin/trippy_slo_audit.py --target 10.91.20.20 --proto tcp --port 8080 --cycles 10").stdout)
    (CAP / "trippy-tcp-8080.json").write_text(json.dumps(tcp_res, indent=2) + "\n")
    tcp_hops = [h["ips"][0] if h["ips"] else None for h in tcp_res["hops"]]
    ok4 = (tcp_hops == ["10.91.10.1", "10.91.12.2", "10.91.20.20"] and tcp_res["slo_status"] == "HEALTHY")
    record("T4_TRIPPY_TCP_SYN_MODE_APP_PORT_8080", ok4, f"tcp_hops={tcp_hops}, h3_avg={tcp_res['hops'][-1]['avg_ms']:.2f}ms, slo={tcp_res['slo_status']}")

    # T5: ICMP Remediation verification confirms full SLO recovery
    rec = json.loads(dexec(nodes["NetMon-Trippy-Probe"], "python3 /usr/local/bin/trippy_slo_audit.py --target 10.91.20.20 --proto icmp --cycles 12").stdout)
    (CAP / "trippy-recovered.json").write_text(json.dumps(rec, indent=2) + "\n")
    rec_max_avg = max(h["avg_ms"] for h in rec["hops"]) if rec["hops"] else 999
    rec_max_loss = max(h["loss_pct"] for h in rec["hops"]) if rec["hops"] else 100
    ok5 = (rec["slo_status"] == "HEALTHY" and rec_max_avg < 15.0 and rec_max_loss == 0.0)
    record("T5_REMEDIATION_RESTORES_HEALTHY_SLO", ok5, f"rec_max_avg={rec_max_avg:.2f}ms, rec_max_loss={rec_max_loss:.1f}%, slo={rec['slo_status']}")

    # T6: Stop tcpdump on R2-Core-FRR eth0, export PCAP, verify trace packets & 0 WAN packets
    dexec(nodes["R2-Core-FRR"], "pkill -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "trippy-bgp-path.pcap"
    subprocess.run(["docker", "cp", f"{nodes['R2-Core-FRR']}:/tmp/trippy-bgp-path.pcap", str(pcap_local)], check=True)
    dump = dexec(nodes["R2-Core-FRR"], "tcpdump -nn -r /tmp/trippy-bgp-path.pcap 2>/dev/null").stdout
    probe_pkts = sum(1 for ln in dump.splitlines() if "10.91.10.10" in ln)
    wan_pkts = sum(1 for ln in dump.splitlines() if "192.0.2." in ln)
    pcap_bytes = pcap_local.stat().st_size
    ok6 = (pcap_bytes > 1000 and probe_pkts >= 40 and wan_pkts == 0)
    record("T6_WIRE_PCAP_MULTI_HOP_TRACES_ZERO_WAN", ok6, f"pcap_bytes={pcap_bytes}, probe_trace_pkts={probe_pkts}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary_lines = [
        "=== Trippy 0.13.0 Multi-Hop eBGP Path Diagnostics Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(summary_lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
