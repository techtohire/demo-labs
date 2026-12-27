#!/usr/bin/env python3
"""Automated 6-check end-to-end verification for VictoriaMetrics + vmalert SecOps GNS3 Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.parse
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-victoriametrics-secops-metricsql-alerting"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def get_lab():
    projs = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = api("GET", f"/projects/{pid}/nodes")
    links = api("GET", f"/projects/{pid}/links")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}
    nids = {n["name"]: n["node_id"] for n in nodes}
    dmz_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["Edge-FRR"] in ids and nids["DMZ-Web-App"] in ids:
            dmz_link = lk["link_id"]
            break
    return pid, cids, dmz_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def vm_query(vm_cid, expr):
    q = urllib.parse.quote(expr)
    r = dexec(vm_cid, f"curl -fsS 'http://127.0.0.1:8428/api/v1/query?query={q}'")
    return json.loads(r.stdout)


def main():
    pid, cids, dmz_link = get_lab()
    wan, edge, dmz, vm = cids["WAN-Attacker"], cids["Edge-FRR"], cids["DMZ-Web-App"], cids["SecOps-VictoriaMetrics"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: Stack health, versions & OOB-NAT air-gap
    vm_ver = dexec(vm, "/usr/local/bin/victoria-metrics-prod -version").stdout.strip()
    vmalert_ver = dexec(vm, "/usr/local/bin/vmalert-prod -version").stdout.strip()
    vm_health = dexec(vm, "curl -fsS http://127.0.0.1:8428/health").stdout.strip()
    oob_state = dexec(vm, "cat /sys/class/net/eth1/operstate").stdout.strip()
    dmz_health = dexec(wan, "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://172.16.240.10:8080/health', timeout=3).read().decode())\"").stdout.strip()
    c1_ok = ("v1." in vm_ver) and ("v1." in vmalert_ver) and (vm_health == "OK") and (oob_state == "down") and ('"ok"' in dmz_health)
    record(1, "VictoriaMetrics + vmalert health & air-gapped OOB-NAT", c1_ok,
           f"VM={vm_ver.splitlines()[0]} | health={vm_health} | OOB-eth1={oob_state} | DMZ={dmz_health}")

    # CHECK 2: Cross-zone routed Promscrape targets UP
    time.sleep(5)
    targets_raw = dexec(vm, "curl -fsS http://127.0.0.1:8428/api/v1/targets").stdout
    targets = json.loads(targets_raw).get("data", {}).get("activeTargets", [])
    up_jobs = sorted([t["labels"]["job"] for t in targets if t.get("health") == "up"])
    c2_ok = ("dmz-web-app" in up_jobs) and ("edge-frr-firewall" in up_jobs)
    record(2, "Routed cross-zone Promscrape targets UP across Edge-FRR", c2_ok,
           f"active_up_jobs={up_jobs} (total targets={len(targets)})")

    # CHECK 3: Baseline clean traffic & zero false-positive alerts
    dexec(wan, "python3 -c \"import urllib.request\nfor _ in range(5):\n urllib.request.urlopen('http://172.16.240.10:8080/health', timeout=2).read()\n req=urllib.request.Request('http://172.16.240.10:8080/api/login', headers={'X-Lab-Auth':'valid-session-token'})\n urllib.request.urlopen(req, timeout=2).read()\"")
    time.sleep(5)
    base_alerts = json.loads(dexec(vm, "curl -fsS http://127.0.0.1:8880/api/v1/alerts").stdout)
    firing_base = [a["name"] for a in base_alerts.get("data", {}).get("alerts", []) if a.get("state") == "firing"]
    c3_ok = len(firing_base) == 0
    record(3, "Baseline clean WAN->DMZ traffic produces zero false alerts", c3_ok,
           f"baseline_firing_alerts={firing_base}")

    # CHECK 4: Start GNS3 native wire capture on Edge-FRR:eth1 <-> DMZ-Web-App:eth0 + launch attack + MetricsQL query
    cap_info = api("POST", f"/projects/{pid}/links/{dmz_link}/start_capture",
                   {"capture_file_name": "vm-secops-dmz.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1)

    attack_py = """
import concurrent.futures, time, urllib.request, urllib.error
def hit(url, timeout=1.5):
    try:
        urllib.request.urlopen(url, timeout=timeout).read()
    except Exception:
        pass
# Vector A: 30x HTTP 401 credential stuffing brute force (~4.2s across multiple scrapes)
for _ in range(30):
    hit('http://172.16.240.10:8080/api/login')
    time.sleep(0.14)
# Vector B: 20x HTTP 403 SQLi / traversal probes (~4.0s across multiple scrapes)
for _ in range(20):
    hit('http://172.16.240.10:8080/search?q=1+union+select+1')
    time.sleep(0.20)
# Vector C: 60x rapid parallel connections triggering Edge-FRR >10/s burst 10 DROP rule
with concurrent.futures.ThreadPoolExecutor(max_workers=30) as ex:
    list(ex.map(lambda _: hit('http://172.16.240.10:8080/health', 0.8), range(60)))
"""
    dexec(wan, f"python3 - <<'EOF'\n{attack_py}\nEOF")
    time.sleep(6)
    api("POST", f"/projects/{pid}/links/{dmz_link}/stop_capture")

    q_auth = vm_query(vm, 'sum by (src_ip) (secops_auth_failures_total)')
    q_sqli = vm_query(vm, 'sum by (src_ip) (secops_sqli_probes_total)')
    q_drop = vm_query(vm, 'secops_edge_nft_dropped_packets_total')

    auth_val = int(float(q_auth["data"]["result"][0]["value"][1])) if q_auth["data"]["result"] else 0
    sqli_val = int(float(q_sqli["data"]["result"][0]["value"][1])) if q_sqli["data"]["result"] else 0
    drop_val = int(float(q_drop["data"]["result"][0]["value"][1])) if q_drop["data"]["result"] else 0

    c4_ok = (auth_val >= 25) and (sqli_val >= 15) and (drop_val >= 5)
    record(4, "Multi-vector routed attack telemetry verified via MetricsQL", c4_ok,
           f"auth_failures={auth_val}, sqli_probes={sqli_val}, edge_fw_drops={drop_val}")

    # CHECK 5: Real vmalert-prod firing alerts (MITRE T1110, T1190, T1498) + webhook delivery
    firing_names = []
    webhook_data = {}
    alerts_json = {}
    for _ in range(20):
        alerts_json = json.loads(dexec(vm, "curl -fsS http://127.0.0.1:8880/api/v1/alerts").stdout)
        firing_names = sorted({a["name"] for a in alerts_json.get("data", {}).get("alerts", []) if a.get("state") == "firing"})
        webhook_data = json.loads(dexec(vm, "curl -fsS http://127.0.0.1:9093/captured").stdout)
        wh_names = sorted({a.get("labels", {}).get("alertname", "") for a in webhook_data.get("alerts", [])})
        if len(firing_names) == 3 and len(wh_names) >= 3:
            break
        time.sleep(2)

    expected = ["EdgeFirewallDropSpike", "SecOpsAuthBruteForceSpike", "SecOpsWafProbeBurst"]
    c5_ok = (firing_names == expected) and (webhook_data.get("count", 0) >= 3)
    (CAP_DIR / "vmalert-fired-alerts.json").write_text(json.dumps({
        "vmalert_active_alerts": alerts_json.get("data", {}).get("alerts", []),
        "webhook_captured_sample": webhook_data.get("alerts", [])[:6],
        "webhook_total_deliveries": webhook_data.get("count", 0),
    }, indent=2), encoding="utf-8")
    record(5, "vmalert-prod fires all 3 MITRE alerts & delivers JSON webhook", c5_ok,
           f"firing={firing_names} | webhook_deliveries={webhook_data.get('count', 0)}")

    # CHECK 6: Wire-level GNS3 link PCAP & VictoriaMetrics TSDB status export
    pcap_path = CAP_DIR / "vm-secops-dmz.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/vm-secops-dmz.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    pcap_size = pcap_path.stat().st_size
    tsdb_status = json.loads(dexec(vm, "curl -fsS http://127.0.0.1:8428/api/v1/status/tsdb").stdout)
    (CAP_DIR / "metricsql-query-results.json").write_text(json.dumps({
        "auth_failures": q_auth,
        "sqli_probes": q_sqli,
        "edge_fw_drops": q_drop,
        "tsdb_totalSeries": tsdb_status.get("data", {}).get("totalSeries"),
    }, indent=2), encoding="utf-8")
    total_series = tsdb_status.get("data", {}).get("totalSeries", 0)
    c6_ok = (pcap_size > 4096) and (total_series > 0)
    record(6, "Wire-level DMZ PCAP & VictoriaMetrics TSDB telemetry exported", c6_ok,
           f"pcap_bytes={pcap_size} | tsdb_totalSeries={total_series}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
