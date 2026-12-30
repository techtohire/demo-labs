#!/usr/bin/env python3
"""End-to-end 6-check verification of frr_exporter v1.12.0 eBGP + OSPF Monitoring Lab."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-frr-exporter-bgp-ospf-prometheus-monitoring"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def metric_val(prom_text: str, pattern: str):
    m = re.search(pattern, prom_text, re.M)
    return float(m.group(1)) if m else None

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Capture live Prometheus scrapes on R1-Edge-FRR eth0
    dexec(nodes["R1-Edge-FRR"], "pkill -x tcpdump 2>/dev/null || true; rm -f /tmp/frr-exporter-netmon.pcap; nohup tcpdump -i eth0 -nn -w /tmp/frr-exporter-netmon.pcap 'tcp port 9342' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1)

    # T1: WAN-Scanner blocked on :9342
    w1 = dexec(nodes["WAN-Scanner"], "curl -sS --max-time 2 http://192.0.2.1:9342/metrics", check=False)
    w2 = dexec(nodes["WAN-Scanner"], "curl -sS --max-time 2 http://10.92.10.1:9342/metrics", check=False)
    fw_in = dexec(nodes["R1-Edge-FRR"], "$(command -v iptables-nft || command -v iptables) -L INPUT -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*192\.0\.2\.0/24", fw_in, re.M))
    ok1 = (w1.returncode != 0 and w2.returncode != 0 and drop_pkts >= 2)
    record("T1_WAN_SCANNER_BLOCKED_FROM_EXPORTER_9342", ok1, f"wan_direct_rc={w1.returncode}, wan_mgmt_rc={w2.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: Baseline scrape shows BGP Established (state=1, pfx>=2) & OSPF neighbor Full!
    m_base = dexec(nodes["NetMon-Scraper"], "curl -fsS http://10.92.10.1:9342/metrics").stdout
    (CAP / "frr-metrics-healthy.prom").write_text(m_base)
    bgp_up = metric_val(m_base, r'^frr_bgp_peer_state\{[^}]*peer="10\.92\.12\.2"[^}]*\}\s+([0-9.]+)')
    bgp_pfx = metric_val(m_base, r'^frr_bgp_peer_prefixes_received_count_total\{[^}]*peer="10\.92\.12\.2"[^}]*\}\s+([0-9.]+)')
    ospf_nbr = metric_val(m_base, r'^frr_ospf_neighbors\{[^}]*\}\s+([0-9.]+)')
    if ospf_nbr is None:
        ospf_nbr = metric_val(m_base, r'^frr_ospf_neighbor_state\{[^}]*\}\s+([0-9.]+)')
    ok2 = (bgp_up == 1.0 and (bgp_pfx or 0) >= 2.0 and (ospf_nbr or 0) >= 1.0)
    record("T2_BASELINE_BGP_AND_OSPF_METRICS_UP", ok2, f"bgp_state={bgp_up}, bgp_pfx_rcd={bgp_pfx}, ospf_neighbors={ospf_nbr}")

    # T3: Live BGP neighbor shutdown on R2 -> frr_exporter catches bgp_state=0 while OSPF stays up!
    dexec(nodes["R2-Peer-FRR"], "vtysh -c 'conf t' -c 'router bgp 65102' -c 'neighbor 10.92.12.1 shutdown'")
    time.sleep(2)
    m_down = dexec(nodes["NetMon-Scraper"], "curl -fsS http://10.92.10.1:9342/metrics").stdout
    (CAP / "frr-metrics-bgp-down.prom").write_text(m_down)
    bgp_down_state = metric_val(m_down, r'^frr_bgp_peer_state\{[^}]*peer="10\.92\.12\.2"[^}]*\}\s+([0-9.]+)')
    bgp_down_pfx = metric_val(m_down, r'^frr_bgp_peer_prefixes_received_count_total\{[^}]*peer="10\.92\.12\.2"[^}]*\}\s+([0-9.]+)')
    ospf_during = metric_val(m_down, r'^frr_ospf_neighbors\{[^}]*\}\s+([0-9.]+)')
    if ospf_during is None:
        ospf_during = metric_val(m_down, r'^frr_ospf_neighbor_state\{[^}]*\}\s+([0-9.]+)')
    ok3 = (bgp_down_state == 0.0 and (bgp_down_pfx or 0.0) == 0.0 and (ospf_during or 0) >= 1.0)
    record("T3_LIVE_BGP_FLAP_DETECTED_IN_PROMETHEUS", ok3, f"bgp_state_down={bgp_down_state}, bgp_pfx_down={bgp_down_pfx}, ospf_still_up={ospf_during}")

    # T4: Restore BGP neighbor on R2 -> frr_exporter confirms full recovery (state=1, pfx>=2)
    dexec(nodes["R2-Peer-FRR"], "vtysh -c 'conf t' -c 'router bgp 65102' -c 'no neighbor 10.92.12.1 shutdown'")
    m_rec = ""
    bgp_rec_state = 0.0
    bgp_rec_pfx = 0.0
    for _ in range(20):
        time.sleep(1)
        m_rec = dexec(nodes["NetMon-Scraper"], "curl -fsS http://10.92.10.1:9342/metrics").stdout
        bgp_rec_state = metric_val(m_rec, r'^frr_bgp_peer_state\{[^}]*peer="10\.92\.12\.2"[^}]*\}\s+([0-9.]+)') or 0.0
        bgp_rec_pfx = metric_val(m_rec, r'^frr_bgp_peer_prefixes_received_count_total\{[^}]*peer="10\.92\.12\.2"[^}]*\}\s+([0-9.]+)') or 0.0
        if bgp_rec_state == 1.0 and bgp_rec_pfx >= 2.0:
            break
    (CAP / "frr-metrics-recovered.prom").write_text(m_rec)
    ok4 = (bgp_rec_state == 1.0 and bgp_rec_pfx >= 2.0)
    record("T4_LIVE_BGP_RECOVERY_RESTORES_METRICS", ok4, f"bgp_state_rec={bgp_rec_state}, bgp_pfx_rec={bgp_rec_pfx}")

    # T5: Exporter collector self-health (bgp=1, ospf=1)
    c_bgp = metric_val(m_rec, r'^frr_collector_up\{collector="bgp"\}\s+([0-9.]+)')
    c_ospf = metric_val(m_rec, r'^frr_collector_up\{collector="ospf"\}\s+([0-9.]+)')
    if c_bgp is None:
        c_bgp = metric_val(m_rec, r'^frr_scrape_collector_success\{collector="bgp"\}\s+([0-9.]+)')
    if c_ospf is None:
        c_ospf = metric_val(m_rec, r'^frr_scrape_collector_success\{collector="ospf"\}\s+([0-9.]+)')
    ok5 = (c_bgp == 1.0 and c_ospf == 1.0)
    record("T5_EXPORTER_SELF_HEALTH_AND_SCRAPE_SUCCESS", ok5, f"collector_bgp_up={c_bgp}, collector_ospf_up={c_ospf}")

    # T6: Export live wire PCAP & confirm >= 20 scrape packets and 0 WAN packets
    dexec(nodes["R1-Edge-FRR"], "pkill -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "frr-exporter-netmon.pcap"
    subprocess.run(["docker", "cp", f"{nodes['R1-Edge-FRR']}:/tmp/frr-exporter-netmon.pcap", str(pcap_local)], check=True)
    dump = dexec(nodes["R1-Edge-FRR"], "tcpdump -nn -r /tmp/frr-exporter-netmon.pcap 2>/dev/null").stdout
    scrape_pkts = sum(1 for ln in dump.splitlines() if "10.92.10.10" in ln)
    wan_pkts = sum(1 for ln in dump.splitlines() if "192.0.2." in ln)
    pcap_bytes = pcap_local.stat().st_size
    ok6 = (pcap_bytes > 1000 and scrape_pkts >= 20 and wan_pkts == 0)
    record("T6_WIRE_PCAP_PROMETHEUS_SCRAPES_ZERO_WAN", ok6, f"pcap_bytes={pcap_bytes}, scrape_pkts={scrape_pkts}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    lines = [
        "=== frr_exporter v1.12.0 Live eBGP & OSPF Prometheus Monitoring Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
