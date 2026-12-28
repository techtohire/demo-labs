#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Prometheus Pushgateway SecOps Batch Telemetry Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-pushgateway-secops-batch-telemetry-pipeline")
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
    runner = cids["SecOps-Batch-Runner"]
    wan = cids["WAN-Untrusted"]
    fw = cids["Edge-FRR-FW"]
    pgw = cids["SOC-Pushgateway"]

    ver = dexec(pgw, "/usr/local/bin/pushgateway --version 2>&1 | head -n 1")
    print("=== Prometheus Pushgateway SecOps Batch Telemetry & Hygiene — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (captures TCP/9091 PUT, GET /metrics & DELETE flows!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/pushgateway-secops.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/pushgateway-secops.pcap 'tcp port 9091' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & WAN-Untrusted metric poisoning PUT -> :9091 DROPPED by Edge-FRR-FW!
    oob_runner = dexec(runner, "ip -br link show eth1")
    oob_pgw = dexec(pgw, "ip -br link show eth1")
    spoof_res = dexec(wan, "echo 'secops_spoofed 1' | curl -sf --max-time 2 --data-binary @- -X PUT http://172.16.57.10:9091/metrics/job/spoofed >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_9091 = any("dpt:9091" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_runner and "DOWN" in oob_pgw and spoof_res == "BLOCKED" and drop_9091)
    summary["check1"] = {"oob_down": ("DOWN" in oob_runner and "DOWN" in oob_pgw), "wan_spoof_9091": spoof_res, "fw_drop_9091": drop_9091}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops WAN metric poisoning (:9091)!")
    print(f"    OOB-runner={oob_runner} | wan_spoof={spoof_res} | fw_drop_9091={drop_9091}")
    if c1:
        passed += 1

    # CHECK 2: Authorized SecOps-Batch-Runner pushes baseline CIS compliance & cert expiry metrics!
    dexec(runner, "CIS_FAILED=3 CERT_DAYS=42 /usr/local/bin/push_cis_audit.sh")
    m1 = dexec(runner, "curl -sS http://172.16.57.10:9091/metrics")
    (CAP_DIR / "metrics-phase1.prom").write_text(m1 + "\n")
    c2 = ('secops_cis_failed_controls{env="dmz",instance="dmz-web-01",job="cis_audit"} 3' in m1 and
          'secops_cert_days_remaining{env="dmz",instance="dmz-web-01",job="cis_audit"} 42' in m1 and
          "secops_spoofed" not in m1)
    summary["check2"] = {"baseline_cis_3": ('} 3' in m1), "baseline_cert_42": ('} 42' in m1), "zero_spoofed_metrics": ("secops_spoofed" not in m1)}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Baseline SecOps batch push verified (cis_failed=3, cert_days=42, 0 spoofed)!")
    if c2:
        passed += 1

    # CHECK 3: Live alert spike update atomically overwrites group gauges (cis_failed 3 -> 9, cert_days 42 -> 5)!
    dexec(runner, "CIS_FAILED=9 CERT_DAYS=5 /usr/local/bin/push_cis_audit.sh")
    m2 = dexec(runner, "curl -sS http://172.16.57.10:9091/metrics")
    c3 = ('secops_cis_failed_controls{env="dmz",instance="dmz-web-01",job="cis_audit"} 9' in m2 and
          'secops_cert_days_remaining{env="dmz",instance="dmz-web-01",job="cis_audit"} 5' in m2)
    summary["check3"] = {"spike_cis_9": ('} 9' in m2), "spike_cert_5": ('} 5' in m2)}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Live SecOps alert spike atomically updated gauges (3->9, 42->5 days)!")
    if c3:
        passed += 1

    # CHECK 4: Second independent ephemeral job (vuln_sweep / prod-db-01) coexists cleanly in /api/v1/metrics JSON!
    put_vuln = dexec(
        runner,
        "printf '# TYPE secops_critical_cves gauge\\nsecops_critical_cves{tier=\"db\"} 2\\n' | "
        "curl -sS -o /dev/null -w '%{http_code}' --data-binary @- -X PUT http://172.16.57.10:9091/metrics/job/vuln_sweep/instance/prod-db-01",
    )
    api_json_raw = dexec(runner, "curl -sS http://172.16.57.10:9091/api/v1/metrics")
    (CAP_DIR / "pushgateway-api-metrics.json").write_text(api_json_raw + "\n")
    api_data = json.loads(api_json_raw)
    jobs = sorted({g.get("labels", {}).get("job", "") for g in api_data.get("data", [])})
    c4 = (put_vuln == "200" and "cis_audit" in jobs and "vuln_sweep" in jobs)
    summary["check4"] = {"put_vuln_http": put_vuln, "active_jobs": jobs}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Multi-job grouping verified via /api/v1/metrics (jobs={jobs})!")
    if c4:
        passed += 1

    # CHECK 5: Stale-Metric Hygiene — DELETE /metrics/job/vuln_sweep/instance/prod-db-01 removes ONLY vuln_sweep!
    del_code = dexec(runner, "curl -sS -o /dev/null -w '%{http_code}' -X DELETE http://172.16.57.10:9091/metrics/job/vuln_sweep/instance/prod-db-01")
    m3 = dexec(runner, "curl -sS http://172.16.57.10:9091/metrics")
    (CAP_DIR / "metrics-after-delete.prom").write_text(m3 + "\n")
    c5 = (del_code == "202" and "vuln_sweep" not in m3 and 'job="cis_audit"' in m3)
    summary["check5"] = {"delete_http": del_code, "vuln_sweep_removed": ("vuln_sweep" not in m3), "cis_audit_preserved": ('job="cis_audit"' in m3)}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Stale-metric hygiene DELETE (HTTP {del_code}) purged vuln_sweep & kept cis_audit!")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (TCP/9091 PUT, GET & DELETE!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "pushgateway-secops.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/pushgateway-secops.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/pushgateway-secops.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    p9091 = sum(1 for ln in lines if ".9091" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 5000 and p9091 >= 40)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "p9091_pkts": p9091}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live TCP/9091 PUT, GET /metrics & DELETE flows!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={len(lines)} | p9091={p9091}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "pushgateway-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
