#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for GoAccess Real-Time Perimeter Access Log Forensics Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-goaccess-secops-realtime-access-log-forensics")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def get_cids() -> dict:
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    wan, fw, dmz, soc = cids["WAN-Traffic-Mix"], cids["Edge-FRR-FW"], cids["DMZ-Web-GoAccess"], cids["SOC-Analyst"]

    ver = dexec(dmz, "goaccess --version 2>&1 | head -n 1")
    print("=== GoAccess Real-Time Perimeter Access Log Security Analytics — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Clear NGINX access log & start live wire PCAP on Edge-FRR-FW eth1 (TCP/80 + TCP/8090)
    dexec(dmz, ": > /var/log/nginx/access.log && rm -f /var/www/soc/report.html /var/www/soc/report.json")
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/goaccess-secops.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/goaccess-secops.pcap 'tcp port 80 or tcp port 8090' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & External WAN -> DMZ (:8090) SOC GoAccess Portal DROPPED!
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    oob_soc = dexec(soc, "ip -br link show eth1")
    wan_8090 = dexec(wan, "curl -sf --max-time 2 http://172.16.51.10:8090/report.json >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_8090 = any("8090" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_dmz and "DOWN" in oob_soc and wan_8090 == "BLOCKED" and drop_8090)
    summary["check1"] = {"oob_down": ("DOWN" in oob_dmz and "DOWN" in oob_soc), "wan_8090_blocked": (wan_8090 == "BLOCKED"), "fw_drop_8090": drop_8090}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops unauthorized WAN -> SOC Portal (:8090)!")
    print(f"    OOB-dmz={oob_dmz} | wan_8090={wan_8090} | fw_drop_8090={drop_8090}")
    if c1:
        passed += 1

    # CHECK 2: Generate mixed routed WAN traffic across Edge-FRR-FW into NGINX :80 (20x 200, 15x 403, 10x 404 = 45 total!)
    dexec(
        wan,
        "i=0; while [ $i -lt 10 ]; do curl -s -o /dev/null http://172.16.51.10/; curl -s -o /dev/null http://172.16.51.10/api/v1/health; i=$((i+1)); done; "
        "i=0; while [ $i -lt 5 ]; do curl -s -o /dev/null http://172.16.51.10/admin/config; curl -s -o /dev/null http://172.16.51.10/.env; curl -s -o /dev/null http://172.16.51.10/wp-login.php; i=$((i+1)); done; "
        "i=0; while [ $i -lt 5 ]; do curl -s -o /dev/null http://172.16.51.10/backup.sql; curl -s -o /dev/null http://172.16.51.10/debug/pprof; i=$((i+1)); done",
    )
    time.sleep(1)
    log_lines = int(dexec(dmz, "wc -l < /var/log/nginx/access.log") or "0")
    c2 = (log_lines == 45)
    summary["check2"] = {"nginx_access_log_lines": log_lines}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Routed WAN traffic mix logged 45 combined events in NGINX access.log!")
    print(f"    nginx_log_lines={log_lines} (expected 45: 20x 200, 15x 403, 10x 404)")
    if c2:
        passed += 1

    # CHECK 3: Run GoAccess live to build BOTH interactive HTML dashboard & structured JSON telemetry!
    dexec(dmz, "goaccess /var/log/nginx/access.log --log-format=COMBINED -o /var/www/soc/report.html -o /var/www/soc/report.json")
    html_sz = int(dexec(dmz, "wc -c < /var/www/soc/report.html") or "0")
    json_sz = int(dexec(dmz, "wc -c < /var/www/soc/report.json") or "0")
    c3 = (html_sz > 30000 and json_sz > 1000)
    summary["check3"] = {"report_html_bytes": html_sz, "report_json_bytes": json_sz}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — GoAccess generated live interactive HTML ({html_sz}B) & JSON ({json_sz}B) reports!")
    print(f"    html_bytes={html_sz} | json_bytes={json_sz}")
    if c3:
        passed += 1

    # CHECK 4: Authorized SOC-Analyst pulls /report.json via :8090 & verifies exact 200/403/404 status breakdown!
    raw_json = dexec(soc, "curl -sS http://172.16.51.10:8090/report.json")
    (CAP_DIR / "goaccess-report.json").write_text(raw_json + "\n")
    rep = json.loads(raw_json) if raw_json.startswith("{") else {}
    gen = rep.get("general", {})
    valid_reqs = gen.get("valid_requests", 0)
    failed_reqs = gen.get("failed_requests", -1)
    status_items = rep.get("status_codes", {}).get("data", [])
    status_counts = {}
    for parent in status_items:
        for item in parent.get("items", []):
            code = str(item.get("data", "")).split()[0]
            status_counts[code] = item.get("hits", {}).get("count", 0)
    c4 = (valid_reqs == 45 and failed_reqs == 0 and status_counts.get("200") == 20 and status_counts.get("403") == 15 and status_counts.get("404") == 10)
    summary["check4"] = {"valid_requests": valid_reqs, "failed_requests": failed_reqs, "status_counts": status_counts}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — SOC-Analyst verified exact GoAccess status telemetry (200:20, 403:15, 404:10)!")
    print(f"    valid_reqs={valid_reqs} | failed={failed_reqs} | statuses={status_counts}")
    if c4:
        passed += 1

    # CHECK 5: GoAccess attributes scanner source IP 10.51.30.10, sensitive 403/404 paths & serves HTML dashboard!
    hosts_str = json.dumps(rep.get("hosts", {}))
    nf_str = json.dumps(rep.get("not_found", {}))
    req_str = json.dumps(rep.get("requests", {}))
    has_ip = ("10.51.30.10" in hosts_str)
    has_404_path = ("/backup.sql" in nf_str and "/debug/pprof" in nf_str)
    has_403_path = ("/.env" in req_str and "/admin/config" in req_str)
    html_code = dexec(soc, "curl -sS -o /dev/null -w '%{http_code}' http://172.16.51.10:8090/report.html")
    c5 = (has_ip and has_404_path and has_403_path and html_code == "200")
    summary["check5"] = {"scanner_ip_attributed": has_ip, "not_found_paths_caught": has_404_path, "forbidden_paths_caught": has_403_path, "soc_html_http": html_code}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — GoAccess attributed scanner IP 10.51.30.10 + /.env, /admin/config, /backup.sql!")
    print(f"    ip_ok={has_ip} | 404_paths={has_404_path} | 403_paths={has_403_path} | html_http={html_code}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (WAN :80 mixed traffic + SOC :8090 report retrieval!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "goaccess-secops.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/goaccess-secops.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/goaccess-secops.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    p80 = sum(1 for ln in pcap_dump.splitlines() if ".80:" in ln or ".80 " in ln)
    p8090 = sum(1 for ln in pcap_dump.splitlines() if ".8090:" in ln or ".8090 " in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 50000 and p80 >= 100 and p8090 >= 20)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "port80_pkts": p80, "port8090_pkts": p8090}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures routed WAN :80 probes & SOC :8090 dashboard pull!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | p80={p80} | p8090={p8090}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "goaccess-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
