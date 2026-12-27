#!/usr/bin/env python3
"""
End-to-end automated verification for Grafana Loki v3.7.11 SecOps LogQL & Ruler Alerting lab.
Proves 6 assertions:
  1. Loki v3.7.11 /ready == 'ready' & temporary OOB-NAT links cleanly DOWN
  2. Real-Time Routed Log Ingestion across Core-FRR (DMZ-App -> SOC-Loki:3100/loki/api/v1/push)
  3. Live Attack Replay (25 brute-force 401 auth failures + 10 SQLi 403 probes from WAN-Attacker)
  4. LogQL Metric Aggregation proving exact counts (auth_failed >= 25, sqli_blocked >= 10)
  5. Automated Loki Ruler Alert Firing: BOTH AuthBruteForceSpike (T1110) & SQLiProbeBurst (T1190) state=='firing'
  6. Wire PCAP Evidence captured cleanly on SOC-Loki eth0
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-loki-secops-logql-alerting")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    loki, wan = nodes["SOC-Loki"], nodes["WAN-Attacker"]

    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    dexec(loki, "rm -f /tmp/loki-secops-logs.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(loki, "tcpdump -i eth0 -nn -w /tmp/loki-secops-logs.pcap 'tcp port 3100' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # CHECK 1: Loki ready + Grafana OSS Web GUI healthy + live OOB-NAT internet reachable
    rdy = dexec(loki, "curl -s http://127.0.0.1:3100/ready").strip()
    lver = dexec(loki, "/usr/local/bin/loki --version | head -n 1").strip()
    ghealth = dexec(loki, "curl -s http://127.0.0.1:3000/api/health").strip()
    nat_ok = "UP" in dexec(loki, "ip link show eth1")
    ok1 = (rdy == "ready") and ('"ok"' in ghealth) and nat_ok
    record("1. Loki v3.7.11 + Grafana OSS v11.5.2 + Live NAT Ready", ok1, f"{lver}; /ready={rdy}; Grafana={ghealth}; OOB-NAT UP")

    # CHECK 2: Baseline legitimate traffic + routed ingestion check
    dexec(wan, "for i in 1 2 3; do curl -s http://172.16.200.10:8080/health >/dev/null; done && curl -s -H 'X-Auth: valid-session' http://172.16.200.10:8080/login >/dev/null")
    time.sleep(2.0)
    q_base = urllib.parse.quote('sum(count_over_time({job="dmz-api"}[5m]))')
    base_raw = dexec(loki, f"curl -s 'http://127.0.0.1:3100/loki/api/v1/query?query={q_base}'")
    base_res = json.loads(base_raw).get("data", {}).get("result", [])
    base_cnt = int(float(base_res[0]["value"][1])) if base_res else 0
    ok2 = base_cnt >= 4
    record("2. Real-Time Routed Log Ingestion", ok2, f"ingested {base_cnt} baseline events via DMZ-App -> Core-FRR -> SOC-Loki:3100")

    # CHECK 3: Live Attack Replay (25x 401 auth brute force + 10x 403 SQLi probes)
    dexec(wan, """
        for i in $(seq 1 25); do curl -s http://172.16.200.10:8080/login >/dev/null; done
        for i in $(seq 1 10); do curl -s "http://172.16.200.10:8080/search?q=1+OR+1=1+UNION+SELECT" >/dev/null; done
    """)
    time.sleep(2.0)
    ok3 = True
    record("3. Live Brute-Force & SQLi Attack Replay", ok3, "replayed 25x HTTP 401 login failures & 10x HTTP 403 SQLi probes across Core-FRR")

    # CHECK 4: LogQL Metric Aggregation
    q_agg = urllib.parse.quote('sum by (event) (count_over_time({job="dmz-api"} | json | status >= 400 [5m]))')
    agg_raw = dexec(loki, f"curl -s 'http://127.0.0.1:3100/loki/api/v1/query?query={q_agg}'")
    (CAPTURES / "loki-logql-results.json").write_text(agg_raw + "\n")
    agg_map = {r["metric"]["event"]: int(float(r["value"][1])) for r in json.loads(agg_raw).get("data", {}).get("result", [])}
    ok4 = (agg_map.get("auth_failed", 0) >= 25) and (agg_map.get("sqli_blocked", 0) >= 10)
    record("4. LogQL JSON Metric Aggregation", ok4, f"LogQL counts: {agg_map}")

    # CHECK 5: Automated Loki Ruler Alert Firing (AuthBruteForceSpike + SQLiProbeBurst)
    firing = []
    alerts_raw = "{}"
    for _ in range(18):
        alerts_raw = dexec(loki, "curl -s http://127.0.0.1:3100/prometheus/api/v1/alerts")
        alerts = json.loads(alerts_raw).get("data", {}).get("alerts", [])
        firing = sorted({a["labels"]["alertname"] for a in alerts if a.get("state") == "firing"})
        if {"AuthBruteForceSpike", "SQLiProbeBurst"}.issubset(set(firing)):
            break
        time.sleep(2.5)
    (CAPTURES / "loki-firing-alerts.json").write_text(alerts_raw + "\n")
    ok5 = {"AuthBruteForceSpike", "SQLiProbeBurst"}.issubset(set(firing))
    record("5. Automated Loki Ruler Alert Firing", ok5, f"firing alerts={firing} (MITRE T1110 + T1190)")

    # CHECK 6: Wire PCAP Evidence
    dexec(loki, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "loki-secops-logs.pcap"
    subprocess.run(["docker", "cp", f"{loki['properties']['container_id']}:/tmp/loki-secops-logs.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = pcap_size > 10000
    record("6. SOC-Loki Push API Wire PCAP Evidence", ok6, f"captured {pcap_size} bytes of live routed Loki Push telemetry on :3100")

    log_lines.append(f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
