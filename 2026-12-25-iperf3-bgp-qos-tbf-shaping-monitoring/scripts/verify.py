#!/usr/bin/env python3
"""End-to-end 6-check verification of iperf3 Routed eBGP QoS TBF Shaping & UDP Jitter Lab."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-iperf3-bgp-qos-tbf-shaping-monitoring"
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

    for _ in range(10):
        if dexec(nodes["R1-Edge"], "ip route show 172.16.115.0/24").stdout.strip():
            break
        time.sleep(1.5)

    # Capture header-only (-s 96) so high-throughput iperf3 PCAP stays compact (< 2MB)
    dexec(nodes["Prod-Iperf-Server"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/iperf3-qos.pcap; nohup tcpdump -U -i eth0 -s 96 -c 600 -nn -w /tmp/iperf3-qos.pcap 'port 5201' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: WAN-Flood blocked at R1-Edge
    wan = dexec(nodes["WAN-Flood"], "iperf3 -c 172.16.115.20 -t 1 --connect-timeout 1500", check=False)
    fw_out = dexec(nodes["R1-Edge"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (wan.returncode != 0 and drop_pkts >= 2)
    record("T1_R1_DROPS_WAN_IPERF_FLOOD", ok1, f"wan_rc={wan.returncode}, drop_pkts={drop_pkts}")

    # T2: Unshaped baseline TCP throughput across FRR eBGP (>= 200 Mbps)
    base = json.loads(dexec(nodes["NetOps-Iperf-Client"], "iperf3 -c 172.16.115.20 -t 2 -J").stdout)
    (CAP / "iperf3-baseline-tcp.json").write_text(json.dumps(base["end"]["sum_received"], indent=2) + "\n")
    mbps_base = base["end"]["sum_received"]["bits_per_second"] / 1e6
    ok2 = (mbps_base >= 200.0)
    record("T2_BASELINE_UNSHAPED_TCP_THROUGHPUT", ok2, f"mbps={mbps_base:.1f}")

    # T3: Apply 20 Mbps QoS TBF shaper on R1-Edge eth1 -> iperf3 measures strict 14-24 Mbps SLA cap!
    dexec(nodes["R1-Edge"], "tc qdisc replace dev eth1 root tbf rate 20mbit burst 64kbit latency 50ms")
    time.sleep(0.5)
    shaped = json.loads(dexec(nodes["NetOps-Iperf-Client"], "iperf3 -c 172.16.115.20 -t 3 -J").stdout)
    (CAP / "iperf3-shaped-20m.json").write_text(json.dumps(shaped["end"]["sum_received"], indent=2) + "\n")
    mbps_shaped = shaped["end"]["sum_received"]["bits_per_second"] / 1e6
    ok3 = (14.0 <= mbps_shaped <= 25.0)
    record("T3_TC_TBF_20MBPS_QOS_SHAPER_ENFORCED", ok3, f"shaped_mbps={mbps_shaped:.2f} (target 20 Mbps)")

    # T4: Inject 15ms +/- 4ms WAN jitter with tc netem -> UDP iperf3 measures elevated jitter!
    dexec(nodes["R1-Edge"], "tc qdisc replace dev eth1 root netem delay 15ms 4ms")
    time.sleep(0.5)
    udp = json.loads(dexec(nodes["NetOps-Iperf-Client"], "iperf3 -c 172.16.115.20 -u -b 10M -t 3 -J").stdout)
    (CAP / "iperf3-udp-jitter.json").write_text(json.dumps(udp["end"]["sum"], indent=2) + "\n")
    jitter_ms = udp["end"]["sum"]["jitter_ms"]
    udp_mbps = udp["end"]["sum"]["bits_per_second"] / 1e6
    ok4 = (jitter_ms >= 0.8 and udp_mbps >= 5.0)
    record("T4_IPERF3_UDP_DETECTS_WAN_JITTER", ok4, f"udp_mbps={udp_mbps:.2f}, jitter_ms={jitter_ms:.3f}")

    # T5: Remove tc qdisc -> throughput surges back above 200 Mbps!
    dexec(nodes["R1-Edge"], "tc qdisc del dev eth1 root 2>/dev/null || true", check=False)
    time.sleep(0.5)
    rec = json.loads(dexec(nodes["NetOps-Iperf-Client"], "iperf3 -c 172.16.115.20 -t 2 -J").stdout)
    mbps_rec = rec["end"]["sum_received"]["bits_per_second"] / 1e6
    ok5 = (mbps_rec >= 200.0)
    record("T5_QOS_REMOVAL_RESTORES_LINE_RATE_THROUGHPUT", ok5, f"recovered_mbps={mbps_rec:.1f}")

    # T6: Stop tcpdump and verify routed iperf3 packets only, ZERO WAN-Flood packets
    time.sleep(1.0)
    dexec(nodes["Prod-Iperf-Server"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "iperf3-qos.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-Iperf-Server']}:/tmp/iperf3-qos.pcap", str(pcap_dst)], check=True)
    td = dexec(nodes["Prod-Iperf-Server"], "tcpdump -nn -r /tmp/iperf3-qos.pcap 2>/dev/null").stdout
    cli_pkts = sum(1 for l in td.splitlines() if "10.115.10.10" in l)
    wan_pkts = sum(1 for l in td.splitlines() if "198.51.100.20" in l)
    ok6 = (pcap_dst.stat().st_size > 10000 and cli_pkts >= 200 and wan_pkts == 0)
    record("T6_PCAP_ROUTED_IPERF3_ONLY_ZERO_WAN", ok6, f"pcap_bytes={pcap_dst.stat().st_size}, cli_pkts={cli_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
