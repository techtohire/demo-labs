#!/usr/bin/env python3
"""
End-to-end automated verification for the Prometheus v3.17.0 + Blackbox Exporter v0.30.0 SecOps lab.
Proves 6 assertions:
  1. OSPF Area 0 FULL (Core-FRR <-> Branch-FRR) & OOB-NAT eth1 DOWN
  2. promtool check config + Prometheus & Blackbox Exporter healthy
  3. Healthy Baseline SLA: all 3 Blackbox probes (dmz_http_sla, dmz_tcp_port, branch_icmp_reachability) report probe_success == 1 & 0 alerts firing
  4. Live Incident Fault Injection (DMZ-App :8080 stopped + Branch-FRR eth1 shutdown): Prometheus PromQL rules fire BOTH DMZEndpointDown AND BranchLinkUnreachable (`state == firing`)!
  5. Live Incident Remediation: restore DMZ-App & Branch-FRR eth1 -> all 3 probes return to `probe_success == 1` & 0 alerts firing!
  6. Saved JSON Telemetry & Live Probe PCAP Evidence (`captures/prometheus-blackbox-sla.pcap`)
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-prometheus-blackbox-secops-monitoring")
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


def prom_query(prom_node, expr: str) -> dict:
    raw = dexec(prom_node, f"curl -sf --get --data-urlencode 'query={expr}' http://127.0.0.1:9090/api/v1/query")
    return json.loads(raw)


def prom_alerts(prom_node) -> list:
    raw = dexec(prom_node, "curl -sf http://127.0.0.1:9090/api/v1/alerts")
    return json.loads(raw).get("data", {}).get("alerts", [])


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    prom, core, dmz, br = nodes["SOC-Prometheus"], nodes["Core-FRR"], nodes["DMZ-App"], nodes["Branch-FRR"]
    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    dexec(prom, "rm -f /tmp/prometheus-blackbox-sla.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(prom, "tcpdump -i eth0 -nn -w /tmp/prometheus-blackbox-sla.pcap 'tcp port 8080 or icmp' >/dev/null 2>&1", detach=True)

    # TEST 1: OSPF Area 0 FULL & OOB-NAT Isolation
    nbr = dexec(core, "vtysh -c 'show ip ospf neighbor'")
    rt = dexec(core, "vtysh -c 'show ip route ospf'")
    eth1 = dexec(prom, "ip link show eth1")
    ok1 = ("Full" in nbr) and ("172.16.161.0/24" in rt) and ("DOWN" in eth1)
    record("1. OSPF Area 0 Convergence & OOB Isolation", ok1, "Core-FRR<->Branch-FRR FULL, 172.16.161.0/24 learned, OOB eth1 DOWN")
    log_lines.extend(["--- Core-FRR OSPF Neighbor ---", nbr.strip()])

    # TEST 2: promtool validation & Prometheus/Blackbox runtime
    pt = dexec(prom, "/usr/local/bin/promtool check config /etc/prometheus/prometheus.yml").strip()
    ready = dexec(prom, "curl -sf http://127.0.0.1:9090/-/ready").strip()
    bb_ok = "blackbox_exporter_build_info" in dexec(prom, "curl -sf http://127.0.0.1:9115/metrics")
    ok2 = ("SUCCESS" in pt) and ("Ready" in ready) and bb_ok
    record("2. Prometheus v3.17.0 & Blackbox v0.30.0 Healthy", ok2, "promtool SUCCESS; Prometheus Ready; Blackbox /metrics live")

    # TEST 3: Healthy Baseline SLA (wait up to 24s for 5s scrape + evaluation cycle)
    base_map = {}
    base_alerts = []
    for _ in range(12):
        res = prom_query(prom, "probe_success").get("data", {}).get("result", [])
        base_map = {r["metric"]["job"]: int(r["value"][1]) for r in res}
        base_alerts = [a for a in prom_alerts(prom) if a.get("state") == "firing"]
        if len(base_map) == 3 and all(v == 1 for v in base_map.values()) and len(base_alerts) == 0:
            break
        time.sleep(2)
    ok3 = len(base_map) == 3 and all(v == 1 for v in base_map.values()) and len(base_alerts) == 0
    record("3. Healthy Baseline SLA Probes", ok3, f"probe_success={base_map}; firing_alerts={len(base_alerts)}")
    (CAPTURES / "baseline-probes.json").write_text(json.dumps(base_map, indent=2) + "\n")

    # TEST 4: Live Incident Fault Injection (kill DMZ-App HTTP & shut Branch-FRR eth1)
    dexec(dmz, "killall python3 2>/dev/null || true", check=False)
    dexec(br, "ip link set eth1 down")
    firing_names = set()
    alerts_snapshot = []
    for _ in range(18):
        alerts_snapshot = prom_alerts(prom)
        firing_names = {a["labels"]["alertname"] for a in alerts_snapshot if a.get("state") == "firing"}
        if {"DMZEndpointDown", "BranchLinkUnreachable"}.issubset(firing_names):
            break
        time.sleep(2)
    (CAPTURES / "firing-alerts.json").write_text(json.dumps(alerts_snapshot, indent=2) + "\n")
    ok4 = {"DMZEndpointDown", "BranchLinkUnreachable"}.issubset(firing_names)
    record("4. Live Incident Alert Firing (PromQL)", ok4, f"firing_alerts={sorted(firing_names)}")
    log_lines.extend(["--- Firing Alerts Snapshot ---", json.dumps(alerts_snapshot, indent=2)])

    # TEST 5: Live Remediation & Alert Auto-Resolution
    dexec(dmz, "python3 /opt/dmz_health.py >/dev/null 2>&1", detach=True)
    dexec(br, "ip link set eth1 up")
    rec_map = {}
    rec_firing = []
    for _ in range(18):
        res = prom_query(prom, "probe_success").get("data", {}).get("result", [])
        rec_map = {r["metric"]["job"]: int(r["value"][1]) for r in res}
        rec_firing = [a for a in prom_alerts(prom) if a.get("state") == "firing"]
        if len(rec_map) == 3 and all(v == 1 for v in rec_map.values()) and len(rec_firing) == 0:
            break
        time.sleep(2)
    ok5 = len(rec_map) == 3 and all(v == 1 for v in rec_map.values()) and len(rec_firing) == 0
    record("5. Incident Remediation & Alert Auto-Resolution", ok5, f"recovered probe_success={rec_map}; firing_alerts={len(rec_firing)}")

    # TEST 6: Wire PCAP Evidence
    dexec(prom, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "prometheus-blackbox-sla.pcap"
    subprocess.run(["docker", "cp", f"{prom['properties']['container_id']}:/tmp/prometheus-blackbox-sla.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = pcap_size > 2000
    record("6. Live Blackbox Probe Wire PCAP Evidence", ok6, f"PCAP={pcap_size} bytes")

    log_lines.append(f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
