#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for OpenTelemetry Collector v0.167.0 SecOps Pipeline Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-otel-collector-secops-otlp-pipeline")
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


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    sensor = nodes["Prod-App-Sensor"]
    fw = nodes["Edge-FRR-FW"]
    hub = nodes["OTel-Collector-Hub"]
    wan = nodes["WAN-Spoofer"]

    results = []
    lines = ["=== OpenTelemetry Collector v0.167.0 SecOps OTLP/HTTP Pipeline Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    # Start live wire capture on Edge-FRR-FW eth1
    dexec(fw, "rm -f /tmp/otel-otlp.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/otel-otlp.pcap 'tcp port 4318 or tcp port 8889 or host 10.86.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Edge-FRR-FW drops WAN-Spoofer probes to :4318 OTLP & :8889 Prometheus
    rc_4318, _ = dexec(wan, "nc -z -w 2 172.16.86.10 4318")
    rc_8889, _ = dexec(wan, "nc -z -w 2 172.16.86.10 8889")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    t1_ok = (rc_4318 != 0) and (rc_8889 != 0) and (drop_pkts >= 2)
    record("T1_FW_BLOCKS_WAN_OTLP_AND_PROMETHEUS", t1_ok, f"wan_4318_rc={rc_4318}, wan_8889_rc={rc_8889}, fw_drop_pkts={drop_pkts}")

    # T2: Prod-App-Sensor ships OTLP/HTTP JSON logs & metrics (HTTP 200)
    _, emit_raw = dexec(sensor, "python3 /usr/local/bin/emit_otlp.py")
    emit = json.loads(emit_raw)
    t2_ok = (emit.get("logs_http") == 200) and (emit.get("metrics_http") == 200) and (emit.get("events_sent") == 4)
    record("T2_PROD_SENSOR_OTLP_HTTP_INGESTION_200", t2_ok, f"logs_http={emit.get('logs_http')}, metrics_http={emit.get('metrics_http')}, events_sent={emit.get('events_sent')}")

    # Wait for 500ms batch flush
    time.sleep(1.5)

    # T3: OTel Collector file exporter wrote valid structured OTLP JSONL SIEM log with all 4 records & 2 ERROR alerts
    _, jsonl_raw = dexec(hub, "cat /var/log/otel-siem-logs.jsonl")
    (CAP_DIR / "otel-siem-logs.jsonl").write_text(jsonl_raw + "\n")
    records = []
    for line in jsonl_raw.splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        for rl in obj.get("resourceLogs", []):
            for sl in rl.get("scopeLogs", []):
                records.extend(sl.get("logRecords", []))
    bodies = [r.get("body", {}).get("stringValue", "") for r in records]
    err_count = sum(1 for r in records if r.get("severityText") == "ERROR")
    has_bgp = any("BGP_PREFIX_HIJACK_ALERT" in b for b in bodies)
    has_ssh = any("SSH_BRUTE_FORCE_BLOCKED" in b for b in bodies)
    t3_ok = (len(records) >= 4) and (err_count >= 2) and has_bgp and has_ssh
    record("T3_OTEL_FILE_EXPORTER_SIEM_JSONL_RECORDS", t3_ok, f"log_records={len(records)}, error_alerts={err_count}, bgp_alert={has_bgp}, ssh_alert={has_ssh}")

    # T4: OTel Collector Prometheus exporter (:8889/metrics) exposes secops_firewall_blocked_flows & secops_critical_alerts_active
    _, prom_raw = dexec(sensor, "curl -sS http://172.16.86.10:8889/metrics")
    (CAP_DIR / "otel-prometheus-metrics.prom").write_text("\n".join(l for l in prom_raw.splitlines() if "secops_" in l) + "\n")
    has_blocked = bool(re.search(r'secops_firewall_blocked_flows_total\{[^}]*drop_wan_spoofer[^}]*\}\s+42', prom_raw)) or bool(re.search(r'secops_firewall_blocked_flows\{[^}]*drop_wan_spoofer[^}]*\}\s+42', prom_raw))
    has_crit = bool(re.search(r'secops_critical_alerts_active(?:_ratio)?\{[^}]*critical[^}]*\}\s+2', prom_raw))
    t4_ok = has_blocked and has_crit
    record("T4_PROMETHEUS_EXPORTER_SECOPS_METRICS", t4_ok, f"blocked_flows_42={has_blocked}, critical_alerts_2={has_crit}")

    # T5: Zero forged WAN-Spoofer records in SIEM JSONL & collector healthy
    forged = "wan-spoofer" in jsonl_raw.lower() or "forged" in jsonl_raw.lower()
    _, otel_ps = dexec(hub, "pgrep -x otelcol | wc -l")
    t5_ok = (not forged) and (int(otel_ps.strip() or "0") >= 1)
    record("T5_ZERO_FORGED_WAN_TELEMETRY_AND_HEALTH", t5_ok, f"forged_records={forged}, otelcol_procs={otel_ps.strip()}")

    # T6: Wire PCAP proof on Edge-FRR-FW eth1 (OTLP :4318 + Prom :8889, 0 WAN packets)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "otel-otlp.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/otel-otlp.pcap", str(pcap_path)], check=True)
    _, otlp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/otel-otlp.pcap 'tcp port 4318' 2>/dev/null | wc -l")
    _, prom_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/otel-otlp.pcap 'tcp port 8889' 2>/dev/null | wc -l")
    _, wan_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/otel-otlp.pcap 'host 10.86.30.10' 2>/dev/null | wc -l")
    otlp_pkts = int(otlp_pkts_s.strip() or "0")
    prom_pkts = int(prom_pkts_s.strip() or "0")
    wan_pkts = int(wan_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    t6_ok = (len(raw_pcap) > 1500) and (otlp_pkts >= 12) and (prom_pkts >= 6) and (wan_pkts == 0)
    record("T6_WIRE_PCAP_OTLP_AND_PROMETHEUS_ZERO_WAN", t6_ok, f"pcap_bytes={len(raw_pcap)}, otlp_4318_pkts={otlp_pkts}, prom_8889_pkts={prom_pkts}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
