#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Grafana Loki SecOps LogQL Threat-Hunting Lab (Demo #68)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-loki-secops-logql-threat-hunting-shield")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-App", "Edge-FRR-FW", "Loki-SecOps-Hub", "WAN-Spoofer")}

    results = []
    log_lines = ["=== Grafana Loki v3.7.11 SecOps LogQL Threat-Hunting & Anti-Spoof Verification (Demo #68) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset firewall counters
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (TCP/3100 Loki telemetry)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/loki-secops.pcap")
    dexec(cids["Edge-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/loki-secops.pcap tcp port 3100 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW blocks WAN-Spoofer forged log push to Loki (:3100)
    spoof_payload = '{"streams":[{"stream":{"job":"wan-forged","severity":"info"},"values":[["1700000000000000000","FORGED_WAN_LOG"]]}]}'
    rc_wan, out_wan = dexec(
        cids["WAN-Spoofer"],
        f"curl -sS --max-time 2 -X POST -H 'Content-Type: application/json' -d '{spoof_payload}' http://172.16.69.10:3100/loki/api/v1/push",
    )
    _, fw_cnt = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep 'dpt:3100' | grep DROP | head -n1")
    drop_pkts = int(fw_cnt.split()[0]) if fw_cnt and fw_cnt.split()[0].isdigit() else 0
    t1_ok = rc_wan != 0 and drop_pkts >= 1
    rec("T1_EDGE_FW_BLOCKS_WAN_LOG_POISONING", t1_ok, f"wan_rc={rc_wan}, drop_pkts={drop_pkts}, rule='{fw_cnt}'")

    # TEST 2: Loki TSDB /ready healthy from authorized Prod-App
    rc_rdy, out_rdy = dexec(cids["Prod-App"], "curl -sS --max-time 3 http://172.16.69.10:3100/ready")
    t2_ok = rc_rdy == 0 and out_rdy.strip().lower() == "ready"
    rec("T2_LOKI_TSDB_READY_VERIFIED", t2_ok, f"rc={rc_rdy}, ready_body={out_rdy!r}")

    # TEST 3: Prod-App pushes 6 structured SecOps events across info/warn/critical streams (HTTP 204)
    rc_push, out_push = dexec(cids["Prod-App"], "python3 /usr/local/bin/push_and_hunt.py push http://172.16.69.10:3100")
    push_ok = False
    try:
        pj = json.loads(out_push)
        push_ok = (rc_push == 0 and pj.get("status") == 204 and pj.get("pushed_events") == 6)
    except Exception:
        pass
    rec("T3_STRUCTURED_SECOPS_LOG_INGEST", push_ok, f"rc={rc_push}, response={out_push}")
    time.sleep(1.5)

    # TEST 4: LogQL threat hunt isolates ONLY critical PRIV_ESC events (2 exact hits, 0 info noise)
    rc_hunt, out_hunt = dexec(cids["Prod-App"], "python3 /usr/local/bin/push_and_hunt.py hunt http://172.16.69.10:3100")
    (CAP_DIR / "logql-threat-hunt.json").write_text(out_hunt + "\n")
    hunt_hits = 0
    noise_found = False
    try:
        hj = json.loads(out_hunt)
        for st in hj.get("data", {}).get("result", []):
            for _ts, line in st.get("values", []):
                if "PRIV_ESC" in line:
                    hunt_hits += 1
                if "HEALTH_OK" in line or "SSH_BRUTEFORCE" in line:
                    noise_found = True
    except Exception:
        pass
    t4_ok = rc_hunt == 0 and hunt_hits >= 2 and not noise_found
    rec("T4_LOGQL_PRIV_ESC_THREAT_HUNT", t4_ok, f"rc={rc_hunt}, priv_esc_hits={hunt_hits}, noise_found={noise_found}")

    # TEST 5: LogQL metric aggregation proves 6 total events & 0 wan-forged streams
    rc_cnt, out_cnt = dexec(cids["Prod-App"], "python3 /usr/local/bin/push_and_hunt.py count http://172.16.69.10:3100")
    rc_spf, out_spf = dexec(cids["Prod-App"], "python3 /usr/local/bin/push_and_hunt.py spoof-check http://172.16.69.10:3100")
    (CAP_DIR / "logql-metric-count.json").write_text(out_cnt + "\n")
    total_ingested = 0
    spoof_streams = -1
    try:
        cj = json.loads(out_cnt)
        res_vec = cj.get("data", {}).get("result", [])
        if res_vec:
            total_ingested = int(float(res_vec[0]["value"][1]))
        sj = json.loads(out_spf)
        spoof_streams = len(sj.get("data", {}).get("result", []))
    except Exception:
        pass
    t5_ok = rc_cnt == 0 and rc_spf == 0 and total_ingested >= 6 and spoof_streams == 0
    rec("T5_LOGQL_AGGREGATION_ZERO_SPOOF", t5_ok, f"total_events={total_ingested}, wan_forged_streams={spoof_streams}")

    # TEST 6: Flush & verify live TCP/3100 wire PCAP on Edge-FRR-FW eth1
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "loki-secops-telemetry.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/loki-secops.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/loki-secops.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = pcap_pkts >= 25 and pcap_bytes > 2000
    rec("T6_WIRE_PCAP_LOKI_TELEMETRY", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_3100_pkts={pcap_pkts}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
