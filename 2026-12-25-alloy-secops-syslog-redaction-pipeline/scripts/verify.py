#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Grafana Alloy SecOps Telemetry & PII Redaction Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-alloy-secops-syslog-redaction-pipeline")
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


def push_dmz_events(dmz_cid: str) -> str:
    now_ns = int(time.time() * 1e9)
    payload = {
        "streams": [
            {
                "stream": {"app": "checkout-gw", "env": "prod"},
                "values": [
                    [str(now_ns + 1000), "event=sqli_blocked src=203.0.113.44 api_key=sk_live_99441122 payload=UNION_SELECT"],
                    [str(now_ns + 2000), "event=ssh_bruteforce src=198.51.100.88 user=admin attempts=14"],
                    [str(now_ns + 3000), "event=audit_export actor=svc-billing ssn=123-45-6789 api_key=sk_live_88776655"],
                    [str(now_ns + 4000), "event=sqli_blocked src=203.0.113.99 ssn=987-65-4321 path=/api/orders"],
                ],
            }
        ]
    }
    raw_json = json.dumps(payload)
    return dexec(dmz_cid, f"curl -sS -o /dev/null -w '%{{http_code}}' -H 'Content-Type: application/json' -d '{raw_json}' http://10.44.10.10:9999/loki/api/v1/push")


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    dmz, fw, alloy, siem = cids["DMZ-App-Sensor"], cids["Edge-FRR-FW"], cids["SOC-Alloy"], cids["Core-SIEM"]

    ver = dexec(alloy, "alloy --version 2>&1 | head -n 1")
    print("=== Grafana Alloy SecOps Telemetry & PII Redaction Pipeline — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth2 (Core-SIEM link — proves scrubbed egress!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/alloy-siem.pcap")
    dexec(fw, "nohup tcpdump -i eth2 -U -w /tmp/alloy-siem.pcap 'tcp port 9200' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down & Direct DMZ -> Core-SIEM (:9200) bypass BLOCKED!
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    oob_alloy = dexec(alloy, "ip -br link show eth1")
    bypass = dexec(dmz, "curl -sf --max-time 2 http://10.44.20.10:9200/stats >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_9200 = any("10.44.20.10" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_dmz and "DOWN" in oob_alloy and bypass == "BLOCKED" and drop_9200)
    summary["check1"] = {"oob_down": ("DOWN" in oob_dmz and "DOWN" in oob_alloy), "direct_siem_bypass": bypass, "fw_drop_9200": drop_9200}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops direct DMZ -> Core-SIEM (:9200) bypass!")
    print(f"    OOB-alloy={oob_alloy} | direct_bypass={bypass} | fw_drop_9200={drop_9200}")
    if c1:
        passed += 1

    # CHECK 2: Grafana Alloy v1.23.0 healthy & DMZ sensor pushes 2 raw security event batches with PII -> HTTP 204!
    alloy_ready = dexec(alloy, "curl -sf http://127.0.0.1:12345/-/ready || true")
    push_code = push_dmz_events(dmz)
    time.sleep(1.5)
    push_code2 = push_dmz_events(dmz)
    time.sleep(3)
    c2 = ("Alloy is ready" in alloy_ready and push_code == "204" and push_code2 == "204")
    summary["check2"] = {"alloy_ready": alloy_ready, "dmz_ingest_http_code": push_code, "dmz_ingest_http_code_2": push_code2}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Grafana Alloy ready & ingested DMZ security telemetry batches (HTTP 204)!")
    print(f"    alloy_ready='{alloy_ready}' | ingest_http_codes={push_code},{push_code2}")
    if c2:
        passed += 1

    # Query Core-SIEM /stats
    stats_raw = dexec(siem, "curl -sf http://127.0.0.1:9200/stats")
    stats = json.loads(stats_raw) if stats_raw.startswith("{") else {}
    (CAP_DIR / "siem-stats.json").write_text(json.dumps(stats, indent=2) + "\n")

    # CHECK 3: Verify Core-SIEM received Alloy's forwarded Snappy-Protobuf batches with security events intact!
    c3 = (stats.get("push_batches", 0) >= 1 and stats.get("has_sqli_event") and stats.get("has_ssh_event"))
    summary["check3"] = {"push_batches": stats.get("push_batches"), "sqli": stats.get("has_sqli_event"), "ssh": stats.get("has_ssh_event")}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Core-SIEM received forwarded SQLi & SSH security events from SOC-Alloy!")
    print(f"    batches={stats.get('push_batches')} | sqli={stats.get('has_sqli_event')} | ssh={stats.get('has_ssh_event')}")
    if c3:
        passed += 1

    # CHECK 4: Zero-Leak PII Redaction Proof (0 raw API keys, 0 raw SSNs; redacted markers verified!)
    c4 = (
        stats.get("raw_api_key_leaks") == 0
        and stats.get("raw_ssn_leaks") == 0
        and stats.get("redacted_api_key_hits", 0) >= 2
        and stats.get("redacted_ssn_hits", 0) >= 2
    )
    summary["check4"] = {
        "raw_api_key_leaks": stats.get("raw_api_key_leaks"),
        "raw_ssn_leaks": stats.get("raw_ssn_leaks"),
        "redacted_api_key_hits": stats.get("redacted_api_key_hits"),
        "redacted_ssn_hits": stats.get("redacted_ssn_hits"),
    }
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — PII redaction verified: 0 raw API keys/SSNs leaked; [REDACTED_*] tokens confirmed!")
    print(f"    raw_api_leaks={stats.get('raw_api_key_leaks')} | raw_ssn_leaks={stats.get('raw_ssn_leaks')} | redacted_api={stats.get('redacted_api_key_hits')} | redacted_ssn={stats.get('redacted_ssn_hits')}")
    if c4:
        passed += 1

    # CHECK 5: MITRE ATT&CK T1190 Enrichment Proof via Alloy stage.match + static_labels!
    c5 = bool(stats.get("has_mitre_t1190"))
    summary["check5"] = {"has_mitre_t1190": c5}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Automated Alloy stage.match enriched sqli_blocked alerts with mitre_tactic=T1190!")
    print(f"    mitre_t1190_present={c5}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth2 (Core-SIEM link) — confirms zero raw PII on SIEM wire!
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "alloy-siem.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/alloy-siem.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/alloy-siem.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    wire_pii_leaks = pcap_bytes.count(b"sk_live_") + pcap_bytes.count(b"123-45-6789")
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 800 and total_pkts >= 4 and wire_pii_leaks == 0)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "siem_wire_packets": total_pkts, "wire_pii_leaks": wire_pii_leaks}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics on SIEM link proves scrubbed traffic & 0 plaintext PII leaks!")
    print(f"    pcap_bytes={len(pcap_bytes)} | pkts={total_pkts} | wire_pii_leaks={wire_pii_leaks}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "alloy-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
