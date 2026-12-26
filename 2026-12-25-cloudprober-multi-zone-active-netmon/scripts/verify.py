#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for cloudprober v0.14.7 Multi-Zone Active NetMon Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-cloudprober-multi-zone-active-netmon")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def parse_probe(metrics: str, probe: str) -> tuple[int, int]:
    tot_m = re.search(rf'cloudprober_total\{{[^}}]*probe="{probe}"[^}}]*\}}\s+([0-9.]+)', metrics)
    suc_m = re.search(rf'cloudprober_success\{{[^}}]*probe="{probe}"[^}}]*\}}\s+([0-9.]+)', metrics)
    return int(float(tot_m.group(1))) if tot_m else 0, int(float(suc_m.group(1))) if suc_m else 0


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    mon = nodes["Cloudprober-Monitor"]
    fw = nodes["Edge-FRR-FW"]
    app_a = nodes["App-Service-A"]
    app_b = nodes["App-Service-B"]
    wan = nodes["WAN-Scanner"]

    results = []
    lines = ["=== Cloudprober v0.14.7 Multi-Zone Active Network Monitoring Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    dexec(fw, "rm -f /tmp/cloudprober-netmon.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/cloudprober-netmon.pcap 'tcp port 8080 or host 10.89.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Edge-FRR-FW drops WAN-Scanner probes to Cloudprober :9313 & App-Service-A :8080
    rc_w9313, _ = dexec(wan, "nc -z -w 2 10.89.10.10 9313")
    rc_w8080, _ = dexec(wan, "nc -z -w 2 172.16.89.10 8080")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    t1_ok = (rc_w9313 != 0) and (rc_w8080 != 0) and (drop_pkts >= 2)
    record("T1_FW_DROPS_WAN_SCANNER_PROBES", t1_ok, f"wan_9313_rc={rc_w9313}, wan_8080_rc={rc_w8080}, fw_drop_pkts={drop_pkts}")

    # T2: Baseline Cloudprober metrics confirm App-Service-A HTTP, App-Service-B HTTP & TCP all healthy (100% success)
    time.sleep(2.5)
    _, m_base = dexec(mon, "curl -sS http://127.0.0.1:9313/metrics")
    a_tot0, a_suc0 = parse_probe(m_base, "app_service_a_http")
    b_tot0, b_suc0 = parse_probe(m_base, "app_service_b_http")
    bt_tot0, bt_suc0 = parse_probe(m_base, "app_service_b_tcp")
    t2_ok = (a_suc0 >= 2) and (b_suc0 >= 2) and (bt_suc0 >= 2) and (a_tot0 == a_suc0) and (b_tot0 == b_suc0)
    record("T2_BASELINE_MULTI_PROBE_100PCT_HEALTHY", t2_ok, f"app_a_http={a_suc0}/{a_tot0}, app_b_http={b_suc0}/{b_tot0}, app_b_tcp={bt_suc0}/{bt_tot0}")

    # T3: Inject live App-Service-B outage -> Cloudprober catches exact failures while App-Service-A stays 100% healthy!
    dexec(app_b, "killall python3 2>/dev/null || true")
    time.sleep(3.5)
    _, m_out = dexec(mon, "curl -sS http://127.0.0.1:9313/metrics")
    a_tot1, a_suc1 = parse_probe(m_out, "app_service_a_http")
    b_tot1, b_suc1 = parse_probe(m_out, "app_service_b_http")
    bt_tot1, bt_suc1 = parse_probe(m_out, "app_service_b_tcp")
    b_http_fails = b_tot1 - b_suc1
    b_tcp_fails = bt_tot1 - bt_suc1
    t3_ok = (a_suc1 > a_suc0) and (a_tot1 == a_suc1) and (b_http_fails >= 2) and (b_tcp_fails >= 2)
    record("T3_LIVE_APP_B_OUTAGE_DETECTED_INSTANTLY", t3_ok, f"app_a_healthy={a_suc1}/{a_tot1}, app_b_http_fails={b_http_fails}, app_b_tcp_fails={b_tcp_fails}")

    # T4: Restore App-Service-B -> Cloudprober proves automatic recovery (success counters climb again!)
    dexec(app_b, "SVC_NAME=app-service-b nohup python3 /usr/local/bin/app_health_server.py >/var/log/app.log 2>&1 </dev/null &")
    time.sleep(3.5)
    _, m_rec = dexec(mon, "curl -sS http://127.0.0.1:9313/metrics")
    b_tot2, b_suc2 = parse_probe(m_rec, "app_service_b_http")
    bt_tot2, bt_suc2 = parse_probe(m_rec, "app_service_b_tcp")
    (CAP_DIR / "cloudprober-metrics.prom").write_text("\n".join(l for l in m_rec.splitlines() if l.startswith("cloudprober_")) + "\n")
    t4_ok = (b_suc2 >= b_suc1 + 2) and (bt_suc2 >= bt_suc1 + 2)
    record("T4_LIVE_APP_B_RECOVERY_VERIFIED", t4_ok, f"app_b_http_success={b_suc1}->{b_suc2}, app_b_tcp_success={bt_suc1}->{bt_suc2}")

    # T5: Cloudprober /status endpoint confirms active HTTP + TCP probes healthy
    _, st_raw = dexec(mon, "curl -sS http://127.0.0.1:9313/status")
    (CAP_DIR / "cloudprober-status.txt").write_text(st_raw[:4000] + "\n")
    t5_ok = ("app_service_a_http" in st_raw) and ("app_service_b_http" in st_raw) and ("app_service_b_tcp" in st_raw)
    record("T5_CLOUDPROBER_STATUS_DASHBOARD_ACTIVE", t5_ok, f"status_bytes={len(st_raw)}, probes_listed=3")

    # T6: Wire PCAP proof on Edge-FRR-FW eth1 (routed synthetic probes, 0 WAN packets)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "cloudprober-netmon.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/cloudprober-netmon.pcap", str(pcap_path)], check=True)
    _, tcp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/cloudprober-netmon.pcap 'tcp port 8080' 2>/dev/null | wc -l")
    _, wan_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/cloudprober-netmon.pcap 'host 10.89.30.10' 2>/dev/null | wc -l")
    tcp_pkts = int(tcp_pkts_s.strip() or "0")
    wan_pkts = int(wan_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    t6_ok = (len(raw_pcap) > 2000) and (tcp_pkts >= 60) and (wan_pkts == 0)
    record("T6_WIRE_PCAP_SYNTHETIC_PROBES_ZERO_WAN", t6_ok, f"pcap_bytes={len(raw_pcap)}, tcp_8080_pkts={tcp_pkts}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
