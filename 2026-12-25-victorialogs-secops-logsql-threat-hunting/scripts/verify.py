#!/usr/bin/env python3
"""Automated 6-check verification for VictoriaLogs v1.57.0 SecOps LogsQL Threat-Hunting lab."""
import json
import os
import pathlib
import subprocess
import time
import urllib.parse
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-victorialogs-secops-logsql-threat-hunting"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def logsql_query(soc_cid, query):
    q = urllib.parse.quote(query)
    _, out, _ = dexec(soc_cid, f"curl -fsS 'http://127.0.0.1:9428/select/logsql/query?query={q}'")
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    atk_cid = cids["Attacker-WAN"]
    soc_cid = cids["SOC-VictoriaLogs"]
    passed = 0

    # Find Edge-FRR-FW <-> SOC-VictoriaLogs link for wire PCAP
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    fw_nid = by_name["Edge-FRR-FW"]["node_id"]
    soc_nid = by_name["SOC-VictoriaLogs"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {fw_nid, soc_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: VictoriaLogs v1.57.0 healthy & air-gapped OOB-NAT down
    _, ver, _ = dexec(soc_cid, "/usr/local/bin/victoria-logs-prod -version 2>&1 | head -n 1")
    _, health, _ = dexec(soc_cid, "curl -fsS http://127.0.0.1:9428/health")
    _, eth1_st, _ = dexec(soc_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    c1 = ("1.57.0" in ver) and (health.strip() == "OK") and (eth1_st.strip() == "down")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — VictoriaLogs v1.57.0 healthy & 100% air-gapped SOC")
    print(f"    ver={ver} | health={health} | OOB-eth1={eth1_st.strip()}")
    if c1:
        passed += 1

    # Start GNS3 wire capture on Edge-FRR-FW eth2 <-> SOC-VictoriaLogs eth0
    cap_file = "victorialogs-secops-ingest.pcap"
    if cap_link_id:
        try:
            api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        except Exception:
            pass
        api(
            f"/projects/{pid}/links/{cap_link_id}/start_capture",
            method="POST",
            data={"capture_file_name": cap_file, "data_link_type": "DLT_EN10MB"},
        )
        time.sleep(0.5)

    # CHECK 2: Fail-closed perimeter isolation (Attacker-WAN blocked from direct SOC :9428 access!)
    _, tamper_out, _ = dexec(
        atk_cid,
        "python3 -c 'import socket; s=socket.socket(); s.settimeout(1.2); "
        "rc=s.connect_ex((\"10.32.10.10\",9428)); print(\"BLOCKED\" if rc!=0 else \"EXPOSED\")'",
    )
    c2 = tamper_out.strip() == "BLOCKED"
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Perimeter Edge-FRR-FW blocks direct WAN -> SOC :9428 tampering")
    print(f"    wan_to_soc_9428={tamper_out.strip()}")
    if c2:
        passed += 1

    # CHECK 3: Execute live 3-stage routed multi-vector attack (T1046 FW Drops + T1110 Brute-Force + T1190 WAF SQLi)
    attack_script = r"""
import socket, urllib.request, urllib.error

# Stage A: 6 perimeter port-scan / shadow-port probes (blocked by Edge-FRR-FW -> T1046)
for i in range(6):
    s = socket.socket()
    s.settimeout(0.25)
    try:
        s.connect(("172.16.32.10", 8444))
    except Exception:
        pass
    finally:
        s.close()

# Stage B: 18 auth brute-force attempts (HTTP 401 -> T1110)
auth_401 = 0
for i in range(18):
    req = urllib.request.Request(
        "http://172.16.32.10:8080/api/login",
        data=f"user=admin&pass=guess{i}".encode(),
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=2)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            auth_401 += 1

# Stage C: 12 SQLi & path traversal WAF probes (HTTP 403 -> T1190)
waf_403 = 0
payloads = [
    "/search?q=1+UNION+SELECT+password+FROM+users",
    "/files?name=../../../../etc/passwd",
    "/login?id=1+OR+1=1",
]
for i in range(12):
    url = "http://172.16.32.10:8080" + payloads[i % len(payloads)]
    try:
        urllib.request.urlopen(url, timeout=2)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            waf_403 += 1

# Normal baseline web requests (HTTP 200)
ok_200 = 0
for i in range(5):
    with urllib.request.urlopen("http://172.16.32.10:8080/index", timeout=2) as r:
        if r.status == 200:
            ok_200 += 1

print(f"auth_401={auth_401} waf_403={waf_403} ok_200={ok_200}")
"""
    _, atk_res, _ = dexec(atk_cid, f"python3 - <<'PY'\n{attack_script}\nPY")
    time.sleep(2.0)  # allow fw_log_shipper & VictoriaLogs flush
    c3 = ("auth_401=18" in atk_res) and ("waf_403=12" in atk_res) and ("ok_200=5" in atk_res)
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Live 3-stage routed attack executed (T1046 FW Drops + T1110 + T1190)")
    print(f"    {atk_res}")
    if c3:
        passed += 1

    # CHECK 4: LogsQL threat-hunting aggregation by MITRE ATT&CK technique & source IP
    rows = logsql_query(soc_cid, "mitre_id:in(T1046,T1110,T1190) | stats by (mitre_id, service, src_ip) count() as events | sort by (events) desc")
    (CAP_DIR / "logsql-mitre-summary.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    by_mitre = {}
    for r in rows:
        m = r.get("mitre_id")
        by_mitre[m] = by_mitre.get(m, 0) + int(r.get("events", 0))
    c4 = (by_mitre.get("T1110", 0) >= 18) and (by_mitre.get("T1190", 0) >= 12) and (by_mitre.get("T1046", 0) >= 6)
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — LogsQL threat-hunting query correlates all 3 MITRE techniques across both sensors")
    print(f"    mitre_counts={by_mitre}")
    if c4:
        passed += 1

    # CHECK 5: LogsQL total structured log count & indexed schema verification
    tot_rows = logsql_query(soc_cid, "* | stats count() as total_events")
    total_events = int(tot_rows[0]["total_events"]) if tot_rows else 0
    _, fields_raw, _ = dexec(soc_cid, "curl -fsS 'http://127.0.0.1:9428/select/logsql/field_names?query=*'")
    fields_obj = json.loads(fields_raw)
    field_names = sorted(v["value"] for v in fields_obj.get("values", []))
    c5 = (total_events >= 41) and all(f in field_names for f in ("service", "event_type", "mitre_id", "src_ip"))
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — VictoriaLogs indexed schema & full event volume verified")
    print(f"    total_events={total_events} | fields={field_names}")
    if c5:
        passed += 1

    # CHECK 6: Stop wire capture & save PCAP + structured triage report JSON
    pcap_bytes = 0
    if cap_link_id:
        time.sleep(0.5)
        api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        time.sleep(0.5)
        url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_file}"
        with urllib.request.urlopen(url, timeout=30) as resp:
            pcap_data = resp.read()
        (CAP_DIR / cap_file).write_bytes(pcap_data)
        pcap_bytes = len(pcap_data)

    report = {
        "tool": "VictoriaMetrics/VictoriaLogs v1.57.0",
        "mitre_summary": by_mitre,
        "mitre_rows": rows,
        "total_events": total_events,
        "indexed_fields": field_names,
        "wan_to_soc_9428": tamper_out.strip(),
        "pcap_bytes": pcap_bytes,
    }
    (CAP_DIR / "logsql-triage-report.json").write_text(json.dumps(report, indent=2) + "\n")
    c6 = pcap_bytes >= 3000
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire-level SecOps log-ingestion PCAP & LogsQL triage report captured")
    print(f"    pcap_bytes={pcap_bytes}")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
