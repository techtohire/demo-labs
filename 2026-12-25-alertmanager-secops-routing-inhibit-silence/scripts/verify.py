#!/usr/bin/env python3
"""Automated 6-check verification for Prometheus Alertmanager v0.35.1 SecOps Routing, Inhibition & Silencing lab."""
import datetime
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-alertmanager-secops-routing-inhibit-silence"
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


def post_json_from_sensor(sen_cid, path, payload):
    raw = json.dumps(payload)
    cmd = (
        f"python3 - <<'PY'\n"
        f"import urllib.request\n"
        f"data = {raw!r}.encode()\n"
        f"req = urllib.request.Request('http://10.36.10.10:9093{path}', data=data, headers={{'Content-Type':'application/json'}}, method='POST')\n"
        f"with urllib.request.urlopen(req, timeout=5) as r:\n"
        f"    print(r.status, r.read().decode())\n"
        f"PY"
    )
    _, out, _ = dexec(sen_cid, cmd)
    return out


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    sen_cid = cids["Alert-Sensor"]
    am_cid = cids["SOC-Alertmanager"]
    rx_cid = cids["Incident-Receivers"]
    passed = 0

    # Find Edge-FRR-FW <-> SOC-Alertmanager link for wire PCAP
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    fw_nid = by_name["Edge-FRR-FW"]["node_id"]
    am_nid = by_name["SOC-Alertmanager"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {fw_nid, am_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: Alertmanager v0.35.1 ready, amtool config valid, OOB-NAT down & Sensor->Receivers direct bypass BLOCKED
    _, ver, _ = dexec(am_cid, "/usr/local/bin/alertmanager --version 2>&1 | head -n 1")
    _, ready, _ = dexec(am_cid, "curl -fsS http://127.0.0.1:9093/-/ready")
    _, eth1_st, _ = dexec(am_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    _, bypass_st, _ = dexec(
        sen_cid,
        "python3 -c 'import socket; s=socket.socket(); s.settimeout(1.2); "
        "rc=s.connect_ex((\"172.16.36.10\",9101)); print(\"BLOCKED\" if rc!=0 else \"EXPOSED\")'",
    )
    c1 = ("0.35.1" in ver) and (ready.strip() == "OK") and (eth1_st.strip() == "down") and (bypass_st.strip() == "BLOCKED")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Alertmanager v0.35.1 ready, air-gapped & direct Sensor->Pager bypass BLOCKED")
    print(f"    ver={ver} | ready={ready} | OOB-eth1={eth1_st.strip()} | direct_bypass={bypass_st.strip()}")
    if c1:
        passed += 1

    # Start native GNS3 wire capture on Edge-FRR-FW <-> SOC-Alertmanager
    cap_file = "alertmanager-secops-routing.pcap"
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

    # CHECK 2: Severity-based routing + grouping/dedup (3x P0 DMZ critical -> 1 P0 webhook :9101; 1x core warning -> triage :9102)
    now = datetime.datetime.now(datetime.timezone.utc)
    ends = (now + datetime.timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    starts = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    alerts_batch1 = [
        {"labels": {"alertname": "DMZWebRCEExploit", "severity": "critical", "zone": "dmz", "mitre": "T1190", "instance": f"dmz-{i}"}, "annotations": {"summary": "Critical RCE probe"}, "startsAt": starts, "endsAt": ends}
        for i in (1, 2, 3)
    ] + [
        {"labels": {"alertname": "CorePortScan", "severity": "warning", "zone": "core", "mitre": "T1046", "instance": "core-1"}, "annotations": {"summary": "Core reconnaissance"}, "startsAt": starts, "endsAt": ends}
    ]
    post_json_from_sensor(sen_cid, "/api/v2/alerts", alerts_batch1)
    time.sleep(3.0)

    _, p0_raw, _ = dexec(rx_cid, "cat /tmp/p0_webhooks.jsonl 2>/dev/null || true")
    _, tr_raw, _ = dexec(rx_cid, "cat /tmp/triage_webhooks.jsonl 2>/dev/null || true")
    p0_hooks = [json.loads(l) for l in p0_raw.splitlines() if l.strip()]
    tr_hooks = [json.loads(l) for l in tr_raw.splitlines() if l.strip()]
    c2 = (len(p0_hooks) == 1 and p0_hooks[0]["alert_count"] == 3) and (len(tr_hooks) == 1 and tr_hooks[0]["alerts"][0]["zone"] == "core")
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Alertmanager groups 3x P0 alerts into 1 P0 webhook (:9101) & routes core warning to triage (:9102)")
    print(f"    p0_webhooks={len(p0_hooks)} (grouped_alerts={p0_hooks[0]['alert_count'] if p0_hooks else 0}) | triage_webhooks={len(tr_hooks)}")
    if c2:
        passed += 1

    # CHECK 3: Live Inhibition Rule Proof — warning alert on zone=dmz suppressed by active critical alert on zone=dmz!
    inhibit_alert = [
        {"labels": {"alertname": "DMZPortScanNoise", "severity": "warning", "zone": "dmz", "mitre": "T1046", "instance": "dmz-1"}, "annotations": {"summary": "Noisy scan during active critical"}, "startsAt": starts, "endsAt": ends}
    ]
    post_json_from_sensor(sen_cid, "/api/v2/alerts", inhibit_alert)
    time.sleep(3.0)
    _, all_alerts_raw, _ = dexec(am_cid, "curl -fsS 'http://127.0.0.1:9093/api/v2/alerts?inhibited=true'")
    all_alerts = json.loads(all_alerts_raw)
    dmz_warn = [a for a in all_alerts if a["labels"].get("alertname") == "DMZPortScanNoise"]
    inhibited_by = dmz_warn[0]["status"].get("inhibitedBy", []) if dmz_warn else []
    _, tr_after_inh, _ = dexec(rx_cid, "cat /tmp/triage_webhooks.jsonl 2>/dev/null || true")
    tr_names_after_inh = [al["alertname"] for l in tr_after_inh.splitlines() if l.strip() for al in json.loads(l)["alerts"]]
    c3 = (len(inhibited_by) >= 1) and ("DMZPortScanNoise" not in tr_names_after_inh)
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Inhibition rule suppresses warning storm on zone=dmz (0 spam webhooks sent)")
    print(f"    inhibited_by_count={len(inhibited_by)} | triage_alerts_delivered={tr_names_after_inh}")
    if c3:
        passed += 1

    # CHECK 4: Dynamic Maintenance-Window Silencing Proof via /api/v2/silences!
    silence_payload = {
        "matchers": [{"name": "service", "value": "patch-host", "isRegex": False, "isEqual": True}],
        "startsAt": starts,
        "endsAt": ends,
        "createdBy": "soc-automation",
        "comment": "Scheduled OS patching maintenance window",
    }
    sil_resp = post_json_from_sensor(sen_cid, "/api/v2/silences", silence_payload)
    sil_id = json.loads(sil_resp.split(" ", 1)[1]).get("silenceID", "")
    maint_alert = [
        {"labels": {"alertname": "PatchHostReboot", "severity": "warning", "zone": "mgmt", "service": "patch-host"}, "annotations": {"summary": "Expected reboot"}, "startsAt": starts, "endsAt": ends}
    ]
    post_json_from_sensor(sen_cid, "/api/v2/alerts", maint_alert)
    time.sleep(3.0)
    _, sil_alerts_raw, _ = dexec(am_cid, "curl -fsS 'http://127.0.0.1:9093/api/v2/alerts?silenced=true'")
    sil_alerts = json.loads(sil_alerts_raw)
    patch_al = [a for a in sil_alerts if a["labels"].get("alertname") == "PatchHostReboot"]
    silenced_by = patch_al[0]["status"].get("silencedBy", []) if patch_al else []
    _, tr_final_raw, _ = dexec(rx_cid, "cat /tmp/triage_webhooks.jsonl 2>/dev/null || true")
    tr_final_names = [al["alertname"] for l in tr_final_raw.splitlines() if l.strip() for al in json.loads(l)["alerts"]]
    c4 = (sil_id in silenced_by) and ("PatchHostReboot" not in tr_final_names)
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Maintenance-window silence suppresses PatchHostReboot cleanly (0 pager noise)")
    print(f"    silence_id={sil_id[:12]}... | silenced_by_match={sil_id in silenced_by}")
    if c4:
        passed += 1

    # CHECK 5: Archive receiver logs & amtool alert summary
    _, p0_final_raw, _ = dexec(rx_cid, "cat /tmp/p0_webhooks.jsonl 2>/dev/null || true")
    (CAP_DIR / "p0-pager-webhooks.jsonl").write_text(p0_final_raw + "\n")
    (CAP_DIR / "triage-webhooks.jsonl").write_text(tr_final_raw + "\n")
    _, amtool_out, _ = dexec(am_cid, "/usr/local/bin/amtool --alertmanager.url=http://127.0.0.1:9093 alert --inhibited --silenced")
    (CAP_DIR / "amtool-alerts.txt").write_text(amtool_out + "\n")
    c5 = ("DMZWebRCEExploit" in p0_final_raw) and ("CorePortScan" in tr_final_raw) and ("DMZPortScanNoise" in amtool_out)
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Incident Receiver webhooks & amtool CLI state audit verified")
    print(f"    p0_bytes={len(p0_final_raw)} | triage_bytes={len(tr_final_raw)}")
    if c5:
        passed += 1

    # CHECK 6: Stop wire capture & save PCAP + Alertmanager audit JSON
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

    audit = {
        "tool": "prometheus/alertmanager v0.35.1",
        "direct_bypass": bypass_st.strip(),
        "p0_grouped_alerts": p0_hooks[0]["alert_count"] if p0_hooks else 0,
        "triage_delivered": tr_final_names,
        "inhibited_by_count": len(inhibited_by),
        "silence_id": sil_id,
        "pcap_bytes": pcap_bytes,
    }
    (CAP_DIR / "alertmanager-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    c6 = pcap_bytes >= 3000
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire-level Alertmanager ingestion & webhook dispatch PCAP captured")
    print(f"    pcap_bytes={pcap_bytes}")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
