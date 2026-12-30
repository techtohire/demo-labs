#!/usr/bin/env python3
"""End-to-end 6-check verification of czerwonk/bird_exporter v1.7.3 on BIRD 2.14 + FRR eBGP/OSPF."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-bird-exporter-bgp-ospf-prometheus-monitoring"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def parse_metric(text, name, label_substr):
    for line in text.splitlines():
        if line.startswith(name + "{") and label_substr in line:
            return float(line.split()[-1])
    return None

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Start packet-buffered capture on BIRD-Edge for :9324 scrapes across eth1 & eth2
    dexec(nodes["BIRD-Edge"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/bird-exporter.pcap; nohup tcpdump -U -i any -nn -w /tmp/bird-exporter.pcap 'tcp port 9324' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: WAN-Probe blocked from scraping :9324
    wan_try = dexec(nodes["WAN-Probe"], "curl -sS --max-time 2 http://198.51.100.1:9324/metrics", check=False)
    fw_out = dexec(nodes["BIRD-Edge"], "$(command -v iptables-nft || command -v iptables) -L INPUT -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*dpt:9324", fw_out, re.M))
    ok1 = (wan_try.returncode != 0 and drop_pkts >= 2)
    record("T1_WAN_METRICS_SCRAPE_DROPPED", ok1, f"wan_rc={wan_try.returncode}, drop_pkts={drop_pkts}")

    # T2: Baseline eBGP + OSPF telemetry UP & importing FRR prefixes
    metrics_up = ""
    bgp_up = ospf_up = imp_cnt = None
    for _ in range(10):
        metrics_up = dexec(nodes["NetOps-Monitor"], "curl -sS http://172.16.105.1:9324/metrics").stdout
        bgp_up = parse_metric(metrics_up, "bird_protocol_up", 'name="ebgp_frr_core"')
        ospf_up = parse_metric(metrics_up, "bird_protocol_up", 'name="ospf_core"')
        imp_cnt = parse_metric(metrics_up, "bird_protocol_prefix_import_count", 'name="ebgp_frr_core"')
        if bgp_up == 1.0 and ospf_up == 1.0 and (imp_cnt or 0) >= 2.0:
            break
        time.sleep(2.0)
    (CAP / "bird-metrics-baseline.txt").write_text("\n".join(l for l in metrics_up.splitlines() if l.startswith("bird_protocol_")) + "\n")
    ok2 = (bgp_up == 1.0 and ospf_up == 1.0 and (imp_cnt or 0) >= 2.0)
    record("T2_BASELINE_BIRD_BGP_AND_OSPF_TELEMETRY_UP", ok2, f"bgp_up={bgp_up}, ospf_up={ospf_up}, bgp_imports={imp_cnt}")

    # T3: Disable eBGP session -> bird_protocol_up flips 1 -> 0 while OSPF stays 1
    dexec(nodes["BIRD-Edge"], "birdc -s /run/bird/bird.ctl disable ebgp_frr_core")
    time.sleep(2.0)
    metrics_down = dexec(nodes["NetOps-Monitor"], "curl -sS http://172.16.105.1:9324/metrics").stdout
    bgp_down = parse_metric(metrics_down, "bird_protocol_up", 'name="ebgp_frr_core"')
    ospf_still = parse_metric(metrics_down, "bird_protocol_up", 'name="ospf_core"')
    (CAP / "bird-metrics-bgp-down.txt").write_text("\n".join(l for l in metrics_down.splitlines() if l.startswith("bird_protocol_")) + "\n")
    ok3 = (bgp_down == 0.0 and ospf_still == 1.0)
    record("T3_LIVE_BGP_SHUTDOWN_DETECTED_ZERO_WHILE_OSPF_UP", ok3, f"bgp_up={bgp_down}, ospf_up={ospf_still}")

    # T4: Re-enable eBGP -> recovers back to 1 with >=2 imported prefixes
    dexec(nodes["BIRD-Edge"], "birdc -s /run/bird/bird.ctl enable ebgp_frr_core")
    bgp_rec = imp_rec = None
    for _ in range(10):
        time.sleep(2.0)
        m_rec = dexec(nodes["NetOps-Monitor"], "curl -sS http://172.16.105.1:9324/metrics").stdout
        bgp_rec = parse_metric(m_rec, "bird_protocol_up", 'name="ebgp_frr_core"')
        imp_rec = parse_metric(m_rec, "bird_protocol_prefix_import_count", 'name="ebgp_frr_core"')
        if bgp_rec == 1.0 and (imp_rec or 0) >= 2.0:
            break
    ok4 = (bgp_rec == 1.0 and (imp_rec or 0) >= 2.0)
    record("T4_BGP_RECOVERY_RESTORES_METRIC_AND_PREFIXES", ok4, f"bgp_up={bgp_rec}, bgp_imports={imp_rec}")

    # T5: End-to-end data plane verification (NetOps-Monitor -> FRR-Core 10.205.20.1 via BIRD eBGP)
    ping = dexec(nodes["NetOps-Monitor"], "ping -c 3 -W 2 10.205.20.1", check=False)
    ok5 = (ping.returncode == 0 and "0% packet loss" in ping.stdout)
    record("T5_DATA_PLANE_REACHABILITY_OVER_BIRD_EBGP", ok5, f"ping_rc={ping.returncode}")

    # T6: Stop tcpdump and verify authorized LAN scrapes & zero accepted WAN scrapes
    time.sleep(1.0)
    dexec(nodes["BIRD-Edge"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "bird-exporter.pcap"
    subprocess.run(["docker", "cp", f"{nodes['BIRD-Edge']}:/tmp/bird-exporter.pcap", str(pcap_dst)], check=True)
    td = dexec(nodes["BIRD-Edge"], "tcpdump -nn -r /tmp/bird-exporter.pcap 2>/dev/null").stdout
    mon_pkts = sum(1 for l in td.splitlines() if "172.16.105.10" in l)
    wan_reply_pkts = sum(1 for l in td.splitlines() if "198.51.100.1.9324 > 198.51.100.20" in l)
    ok6 = (pcap_dst.stat().st_size > 1000 and mon_pkts >= 15 and wan_reply_pkts == 0)
    record("T6_SCRAPE_PCAP_AUTHORIZED_ONLY_ZERO_WAN_REPLIES", ok6, f"pcap_bytes={pcap_dst.stat().st_size}, mon_pkts={mon_pkts}, wan_reply_pkts={wan_reply_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
