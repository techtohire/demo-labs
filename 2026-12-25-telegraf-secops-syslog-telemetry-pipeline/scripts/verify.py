#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for the Telegraf SecOps Telemetry Pipeline."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-telegraf-secops-syslog-telemetry-pipeline")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise SystemExit(f"FAIL: project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-Sensor", "Edge-FRR-FW", "SOC-Telegraf", "WAN-Spoofer")}

    _, ver = dexec(cids["SOC-Telegraf"], "telegraf --version")
    lines = [
        "=== Telegraf SecOps Syslog, Webhook & Secret Redaction Pipeline — Live Verification ===",
        f"Tool: {ver}",
    ]
    passed = 0

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ SOC-Telegraf link)
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/telegraf-secops.pcap && nohup tcpdump -U -i eth1 -w /tmp/telegraf-secops.pcap 'tcp port 8080 or tcp port 6514 or tcp port 9273' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Edge-FRR-FW drops WAN-Spoofer attempts to poison :8080 & scrape :9273
    _, oob_state = dexec(cids["SOC-Telegraf"], "cat /sys/class/net/eth1/operstate")
    rc_w8080, _ = dexec(
        cids["WAN-Spoofer"],
        "curl -sS --max-time 2 -X POST http://172.16.61.10:8080/secops -d '{\"event_type\":\"fake_spoof\",\"count\":99}'",
    )
    rc_w9273, _ = dexec(cids["WAN-Spoofer"], "curl -sS --max-time 2 http://172.16.61.10:9273/metrics")
    _, fw_cnt = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '8080,6514,9273' | grep DROP")
    fw_drop = any(int(tok) > 0 for tok in fw_cnt.split()[:1] if tok.isdigit())
    if oob_state == "down" and rc_w8080 != 0 and rc_w9273 != 0 and fw_drop:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Edge-FRR-FW blocks WAN-Spoofer on :8080 & :9273!")
        lines.append(f"    oob_eth1={oob_state} | wan_8080_rc={rc_w8080} | wan_9273_rc={rc_w9273} | fw_drop_rule=HIT")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, w8080={rc_w8080}, w9273={rc_w9273}, fw={fw_cnt}")

    # CHECK 2: Authorized Prod-Sensor posts JSON security alert -> Telegraf ingests + enriches soc_tier
    payload1 = json.dumps({
        "event_type": "ssh_bruteforce",
        "severity": "critical",
        "src_zone": "prod-edge",
        "actor": "root",
        "src_ip": "198.51.100.77",
        "detail": "42 failed SSH logins detected on bastion-01",
        "alert_score": 95,
    })
    rc2, code2 = dexec(
        cids["Prod-Sensor"],
        f"curl -sS -o /dev/null -w '%{{http_code}}' -X POST -H 'Content-Type: application/json' -d '{payload1}' http://172.16.61.10:8080/secops",
    )
    time.sleep(3)
    _, archive1 = dexec(cids["SOC-Telegraf"], "cat /var/log/telegraf/secops-clean.jsonl 2>/dev/null || true")
    if rc2 == 0 and code2 == "204" and '"ssh_bruteforce"' in archive1 and '"soc_tier":"secops-prod"' in archive1 and "fake_spoof" not in archive1:
        passed += 1
        lines.append("[CHECK 2/6] PASS — Prod-Sensor HTTP JSON alert ingested (204) & enriched with soc_tier=secops-prod!")
    else:
        lines.append(f"[CHECK 2/6] FAIL — rc={rc2}, code={code2}, archive={archive1[:220]}")

    # CHECK 3: In-flight [[processors.regex]] redacts leaked API secret before writing output
    payload2 = json.dumps({
        "event_type": "secret_leak_alert",
        "severity": "high",
        "src_zone": "ci-runner",
        "actor": "deploy-bot",
        "src_ip": "10.61.10.10",
        "detail": "Blocked outbound curl carrying credential sk-live-SUPERSECRET60 in header",
        "alert_score": 88,
    })
    rc3, code3 = dexec(
        cids["Prod-Sensor"],
        f"curl -sS -o /dev/null -w '%{{http_code}}' -X POST -H 'Content-Type: application/json' -d '{payload2}' http://172.16.61.10:8080/secops",
    )
    time.sleep(3)
    _, archive2 = dexec(cids["SOC-Telegraf"], "cat /var/log/telegraf/secops-clean.jsonl 2>/dev/null || true")
    if rc3 == 0 and code3 == "204" and "[REDACTED_SECRET]" in archive2 and "SUPERSECRET60" not in archive2:
        passed += 1
        lines.append("[CHECK 3/6] PASS — processors.regex scrubbed sk-live-SUPERSECRET60 -> [REDACTED_SECRET] (0 raw leaks)!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — rc={rc3}, code={code3}, redacted={'[REDACTED_SECRET]' in archive2}, leaked={'SUPERSECRET60' in archive2}")

    # CHECK 4: RFC 5424 TCP Syslog ingestion + secret scrubbing over TCP/6514
    syslog_msg = "<134>1 2026-12-25T18:30:00Z prod-fw01 edge-secops 4120 ID60 - Blocked lateral probe with token sk-live-SYSLOGKEY60 from 198.51.100.88"
    rc4, _ = dexec(
        cids["Prod-Sensor"],
        f"python3 -c \"import socket; s=socket.create_connection(('172.16.61.10',6514),timeout=5); s.sendall({(syslog_msg + chr(10))!r}.encode()); s.close()\"",
    )
    time.sleep(3)
    _, archive3 = dexec(cids["SOC-Telegraf"], "cat /var/log/telegraf/secops-clean.jsonl 2>/dev/null || true")
    if rc4 == 0 and '"name":"syslog"' in archive3 and "edge-secops" in archive3 and "SYSLOGKEY60" not in archive3 and archive3.count("[REDACTED_SECRET]") >= 2:
        passed += 1
        lines.append("[CHECK 4/6] PASS — RFC 5424 TCP/6514 syslog parsed (edge-secops) & token redacted in-flight!")
    else:
        lines.append(f"[CHECK 4/6] FAIL — rc={rc4}, has_syslog={'syslog' in archive3}, redacted_cnt={archive3.count('[REDACTED_SECRET]')}")

    # CHECK 5: Live Prometheus Exporter on :9273/metrics
    rc5, metrics = dexec(cids["Prod-Sensor"], "curl -sS http://172.16.61.10:9273/metrics")
    has_secops = "secops_events_alert_score" in metrics
    has_syslog = "syslog_version" in metrics or "syslog_procid" in metrics or "syslog_severity_code" in metrics
    has_internal = "internal_agent_metrics_written" in metrics
    if rc5 == 0 and has_secops and has_syslog and has_internal:
        passed += 1
        lines.append("[CHECK 5/6] PASS — Prometheus :9273/metrics serves live secops_events, syslog & internal counters!")
    else:
        lines.append(f"[CHECK 5/6] FAIL — rc={rc5}, secops={has_secops}, syslog={has_syslog}, internal={has_internal}")

    # Stop tcpdump & inspect PCAP
    time.sleep(1)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/telegraf-secops.pcap", str(cap_dir / "telegraf-secops.pcap")], check=True)
    (cap_dir / "secops-clean.jsonl").write_text(archive3 + "\n")
    (cap_dir / "prometheus-metrics.txt").write_text("\n".join(metrics.splitlines()[:80]) + "\n")

    pcap_path = cap_dir / "telegraf-secops.pcap"
    pcap_bytes = pcap_path.stat().st_size
    _, dump_txt = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/telegraf-secops.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p8080 = sum(1 for ln in pkt_lines if ".8080" in ln)
    p6514 = sum(1 for ln in pkt_lines if ".6514" in ln)
    p9273 = sum(1 for ln in pkt_lines if ".9273" in ln)
    if pcap_bytes > 500 and p8080 > 0 and p6514 > 0 and p9273 > 0:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Wire PCAP captures live HTTP :8080, Syslog :6514 & Prometheus :9273 telemetry!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | p8080={p8080} | p6514={p6514} | p9273={p9273}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, p8080={p8080}, p6514={p6514}, p9273={p9273}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
