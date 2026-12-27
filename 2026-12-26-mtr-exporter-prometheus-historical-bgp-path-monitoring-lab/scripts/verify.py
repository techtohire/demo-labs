#!/usr/bin/env python3
"""End-to-end 6-check verification for mgumz/mtr-exporter + Prometheus Historical BGP Path Monitoring Lab."""
import json
import os
import pathlib
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-mtr-exporter-prometheus-historical-bgp-path-monitoring-lab"
)
DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CAPTURES_DIR = DEMO_ROOT / "captures"
CAPTURES_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {res.stderr or res.stdout}")
    return (res.stdout + res.stderr).strip()


def prom_query(prom_cid: str, expr: str) -> list:
    qs = urllib.parse.urlencode({"query": expr})
    code = (
        f"import urllib.request; print(urllib.request.urlopen("
        f"'http://127.0.0.1:9090/api/v1/query?{qs}', timeout=10).read().decode())"
    )
    out = dexec(prom_cid, f"python3 -c {json.dumps(code)}")
    data = json.loads(out)
    assert data.get("status") == "success", f"PromQL error: {data}"
    return data["data"]["result"]


def prom_query_range(prom_cid: str, expr: str, start: float, end: float, step: str = "3s") -> list:
    qs = urllib.parse.urlencode({"query": expr, "start": f"{start:.0f}", "end": f"{end:.0f}", "step": step})
    code = (
        f"import urllib.request; print(urllib.request.urlopen("
        f"'http://127.0.0.1:9090/api/v1/query_range?{qs}', timeout=10).read().decode())"
    )
    out = dexec(prom_cid, f"python3 -c {json.dumps(code)}")
    data = json.loads(out)
    assert data.get("status") == "success", f"PromQL range error: {data}"
    return data["data"]["result"]


def analyze_pcap(pcap_path: pathlib.Path) -> dict:
    raw = pcap_path.read_bytes()
    if len(raw) < 24:
        return {"packets": 0, "icmp": 0, "tcp_8080": 0, "wan_pkts": 0}
    magic = struct.unpack("<I", raw[:4])[0]
    endian = "<" if magic == 0xA1B2C3D4 else ">"
    off = 24
    pkts = icmp = tcp_8080 = wan = 0
    while off + 16 <= len(raw):
        _, _, incl_len, _ = struct.unpack(endian + "IIII", raw[off : off + 16])
        off += 16
        pkt = raw[off : off + incl_len]
        off += incl_len
        pkts += 1
        if len(pkt) < 34:
            continue
        eth_type = struct.unpack("!H", pkt[12:14])[0]
        if eth_type != 0x0800:
            continue
        ihl = (pkt[14] & 0x0F) * 4
        proto = pkt[23]
        src_ip = ".".join(str(b) for b in pkt[26:30])
        dst_ip = ".".join(str(b) for b in pkt[30:34])
        for ip in (src_ip, dst_ip):
            if not (ip.startswith("10.") or ip.startswith("224.") or ip.startswith("255.")):
                wan += 1
        if proto == 1:
            icmp += 1
        elif proto == 6 and len(pkt) >= 14 + ihl + 4:
            sport, dport = struct.unpack("!HH", pkt[14 + ihl : 14 + ihl + 4])
            if sport == 8080 or dport == 8080:
                tcp_8080 += 1
    return {"packets": pkts, "icmp": icmp, "tcp_8080": tcp_8080, "wan_pkts": wan}


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    # Locate MTR-Exporter-Probe <-> R1-Edge-FRR link for live PCAP capture
    cap_link = None
    probe_nid = node_ids["MTR-Exporter-Probe"]
    r1_nid = node_ids["R1-Edge-FRR"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {probe_nid, r1_nid}:
            cap_link = lk
            break
    assert cap_link is not None, "Could not locate MTR-Exporter-Probe <-> R1-Edge-FRR link"

    lines = []
    def log(msg: str):
        print(msg, flush=True)
        lines.append(msg)

    t_start = time.time() - 5
    log("=== Historical Hop-by-Hop Latency & eBGP Path-Change Verification (mgumz/mtr-exporter + Prometheus) ===")

    # Start live GNS3 wire capture on MTR-Exporter-Probe <-> R1-Edge-FRR
    cap_resp = api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/start_capture", {
        "capture_file_name": "mtr-probe-link.pcap",
        "data_link_type": "DLT_EN10MB",
    })
    pcap_filename = cap_resp.get("capture_file_path", "").split("/")[-1] or "mtr-probe-link.pcap"

    checks_passed = 0
    try:
        # CHECK 1: 4-AS Dual-Path FRR eBGP Convergence
        bgp_ok = False
        bgp_table = ""
        for _ in range(30):
            bgp_table = dexec(nodes["R1-Edge-FRR"], 'vtysh -c "show bgp ipv4 unicast 10.174.50.10/32"')
            if "10.174.12.2" in bgp_table and "10.174.13.2" in bgp_table and "best (" in bgp_table.lower():
                # Ensure 10.174.12.2 (LP 200) is selected best
                rib = dexec(nodes["R1-Edge-FRR"], 'vtysh -c "show ip route 10.174.50.10/32"')
                if "10.174.12.2" in rib:
                    bgp_ok = True
                    break
            time.sleep(1)
        assert bgp_ok, f"eBGP did not converge via R2-Primary:\n{bgp_table}"
        log("[PASS] Check 1: 4-AS Dual-Path FRR eBGP converged — R1-Edge selects R2-Primary (10.174.12.2, LP 200) with R3-Backup (10.174.13.2, LP 100) ready.")
        checks_passed += 1

        # CHECK 2: Healthy Baseline in mtr-exporter & Prometheus TSDB
        base_hops = {}
        path_id_primary = None
        for _ in range(30):
            res = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_avg{dst="10.174.50.10"}')
            if len(res) >= 3:
                by_hop = {r["metric"].get("count"): (r["metric"].get("host"), float(r["value"][1])) for r in res}
                if by_hop.get("2", ("", 0))[0] == "10.174.12.2" and by_hop.get("3", ("", 0))[0] == "10.174.50.10":
                    pid_res = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_path_id{hop="last",dst="10.174.50.10"}')
                    if pid_res:
                        base_hops = by_hop
                        path_id_primary = pid_res[0]["value"][1]
                        break
            time.sleep(1.5)
        assert base_hops and path_id_primary is not None, f"Baseline metrics missing from Prometheus: {base_hops}"
        loss_res = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_loss{dst="10.174.50.10"}')
        max_base_loss = max(float(r["value"][1]) for r in loss_res) if loss_res else 100.0
        assert base_hops["1"][1] < 15.0 and base_hops["2"][1] < 15.0 and base_hops["3"][1] < 15.0, f"Baseline RTT too high: {base_hops}"
        assert max_base_loss == 0.0, f"Unexpected baseline loss: {max_base_loss}"
        log(
            f"[PASS] Check 2: Prometheus TSDB scraped healthy baseline via R2-Primary — "
            f"Hop1 {base_hops['1'][0]}={base_hops['1'][1]:.2f}ms, "
            f"Hop2 {base_hops['2'][0]}={base_hops['2'][1]:.2f}ms, "
            f"Hop3 {base_hops['3'][0]}={base_hops['3'][1]:.2f}ms, loss=0.0%, path_id={path_id_primary}."
        )
        checks_passed += 1

        # Wait one more scrape cycle so baseline clearly registers in TSDB range
        time.sleep(4)

        # CHECK 3: Mid-Path tc netem Fault Injection on Primary Transit Link (R1-Edge:eth2 -> R2-Primary) & Hop Isolation
        dexec(nodes["R1-Edge-FRR"], "tc qdisc replace dev eth2 root netem delay 55ms loss 20%")
        fault_hops = {}
        fault_loss = {}
        for _ in range(25):
            time.sleep(1.5)
            res = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_avg{dst="10.174.50.10"}')
            by_hop = {r["metric"].get("count"): (r["metric"].get("host"), float(r["value"][1])) for r in res}
            if by_hop.get("2", ("", 0))[1] >= 35.0 and by_hop.get("3", ("", 0))[1] >= 35.0 and by_hop.get("1", ("", 99))[1] < 15.0:
                lres = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_loss{dst="10.174.50.10"}')
                fault_loss = {r["metric"].get("count"): float(r["value"][1]) for r in lres}
                fault_hops = by_hop
                break
        assert fault_hops, "Prometheus TSDB did not observe isolated Hop 2/3 latency spike after tc netem!"
        log(
            f"[PASS] Check 3: tc netem fault isolated in Prometheus TSDB — "
            f"Hop1 {fault_hops['1'][0]}={fault_hops['1'][1]:.2f}ms (clean), "
            f"Hop2 {fault_hops['2'][0]}={fault_hops['2'][1]:.2f}ms (loss={fault_loss.get('2', 0):.1f}%), "
            f"Hop3 {fault_hops['3'][0]}={fault_hops['3'][1]:.2f}ms (loss={fault_loss.get('3', 0):.1f}%)."
        )
        checks_passed += 1

        # Wait one more scrape cycle so spike persists in range history
        time.sleep(4)

        # CHECK 4: Live eBGP Failover to R3-Backup-FRR & Path-ID Shift in Prometheus
        dexec(nodes["R1-Edge-FRR"], 'vtysh -c "conf t" -c "router bgp 65701" -c "neighbor 10.174.12.2 shutdown"')
        failover_hops = {}
        path_id_backup = None
        for _ in range(30):
            time.sleep(1.5)
            pid_res = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_path_id{hop="last",dst="10.174.50.10"}')
            new_pids = [r["value"][1] for r in pid_res if r["value"][1] != path_id_primary]
            if new_pids:
                res = prom_query(nodes["Prometheus-TSDB"], 'mtr_report_avg{dst="10.174.50.10"}')
                hop2_b = next((r for r in res if r["metric"].get("count") == "2" and r["metric"].get("host") == "10.174.13.2"), None)
                hop3_b = next((r for r in res if r["metric"].get("count") == "3" and r["metric"].get("path_id") == new_pids[0]), None)
                if hop2_b and hop3_b and float(hop3_b["value"][1]) < 15.0:
                    failover_hops = {
                        "2": (hop2_b["metric"]["host"], float(hop2_b["value"][1])),
                        "3": (hop3_b["metric"]["host"], float(hop3_b["value"][1])),
                    }
                    path_id_backup = new_pids[0]
                    break
        assert failover_hops and path_id_backup != path_id_primary, f"Failover to R3-Backup not reflected in Prometheus: {failover_hops}"
        log(
            f"[PASS] Check 4: eBGP failover captured in Prometheus TSDB — "
            f"Hop2 switched 10.174.12.2 -> {failover_hops['2'][0]} ({failover_hops['2'][1]:.2f}ms), "
            f"Hop3 {failover_hops['3'][0]} recovered to {failover_hops['3'][1]:.2f}ms, "
            f"path_id changed {path_id_primary} -> {path_id_backup}."
        )
        checks_passed += 1

        time.sleep(4)
        t_end = time.time() + 2

        # CHECK 5: Historical PromQL /api/v1/query_range Proof (Baseline -> Spike -> Failover Recovery)
        hop3_series = prom_query_range(nodes["Prometheus-TSDB"], 'mtr_report_avg{dst="10.174.50.10",count="3"}', t_start, t_end, "3s")
        hop2_series = prom_query_range(nodes["Prometheus-TSDB"], 'mtr_report_avg{dst="10.174.50.10",count="2"}', t_start, t_end, "3s")
        path_changes = prom_query(nodes["Prometheus-TSDB"], 'changes(max by (dst) (mtr_report_path_id{hop="last",dst="10.174.50.10"})[5m:3s])')

        hop3_vals = [float(v[1]) for s in hop3_series for v in s["values"]]
        hop2_hosts = sorted({s["metric"].get("host", "") for s in hop2_series})
        change_cnt = int(float(path_changes[0]["value"][1])) if path_changes else 0

        assert min(hop3_vals) < 15.0 and max(hop3_vals) >= 35.0, f"Historical range missing spike/recovery curve: {hop3_vals}"
        assert "10.174.12.2" in hop2_hosts and "10.174.13.2" in hop2_hosts, f"Historical Hop 2 routers incomplete: {hop2_hosts}"
        assert change_cnt >= 1, f"Expected PromQL path_id changes >= 1, got {change_cnt}"
        log(
            f"[PASS] Check 5: Historical PromQL query_range verified — "
            f"{len(hop3_vals)} TSDB samples spanning {min(hop3_vals):.2f}ms..{max(hop3_vals):.2f}ms, "
            f"historical Hop 2 routers={hop2_hosts}, changes(mtr_report_path_id)={change_cnt}."
        )
        checks_passed += 1

        # Save raw /metrics sample + Prometheus TSDB JSON snapshot for viewers
        raw_metrics = dexec(nodes["MTR-Exporter-Probe"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/metrics').read().decode())\"")
        (CAPTURES_DIR / "mtr-exporter-metrics.txt").write_text(raw_metrics)
        (CAPTURES_DIR / "prometheus-history-proof.json").write_text(
            json.dumps(
                {
                    "hop2_historical_routers": hop2_hosts,
                    "hop3_rtt_ms_samples": [round(x, 2) for x in hop3_vals],
                    "path_id_primary": path_id_primary,
                    "path_id_backup": path_id_backup,
                    "promql_path_changes_5m": change_cnt,
                },
                indent=2,
            )
        )
    finally:
        # Restore R1-Edge BGP session & clear tc netem so lab returns to clean Primary baseline
        dexec(nodes["R1-Edge-FRR"], "tc qdisc del dev eth2 root 2>/dev/null || true", check=False)
        dexec(nodes["R2-Primary-FRR"], "tc qdisc del dev eth0 root 2>/dev/null || true", check=False)
        dexec(nodes["R1-Edge-FRR"], 'vtysh -c "conf t" -c "router bgp 65701" -c "no neighbor 10.174.12.2 shutdown"', check=False)
        api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/stop_capture")
        time.sleep(1)

    # CHECK 6: Download & Audit Live GNS3 Wire PCAP
    pcap_url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{pcap_filename}"
    pcap_dst = CAPTURES_DIR / "mtr-probe-link.pcap"
    with urllib.request.urlopen(pcap_url, timeout=30) as resp:
        pcap_dst.write_bytes(resp.read())
    stats = analyze_pcap(pcap_dst)
    assert stats["packets"] >= 40 and stats["icmp"] >= 20 and stats["tcp_8080"] >= 10 and stats["wan_pkts"] == 0, f"Unexpected PCAP stats: {stats}"
    log(
        f"[PASS] Check 6: Live wire PCAP verified ({pcap_dst.stat().st_size} bytes, "
        f"{stats['packets']} pkts: icmp={stats['icmp']}, prom_scrape_tcp8080={stats['tcp_8080']}, wan_pkts={stats['wan_pkts']})."
    )
    checks_passed += 1

    log(f"=== SUMMARY: {checks_passed}/6 CHECKS PASSED ===")
    (CAPTURES_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if checks_passed == 6 else 1)


if __name__ == "__main__":
    main()
