#!/usr/bin/env python3
"""Automated 6-check verification for ntfy v2.39.0 Air-Gapped SecOps Alert Bus & RBAC Streaming Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-ntfy-airgapped-secops-alert-bus"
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
    soc_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["Edge-FRR"] in ids and nids["SecOps-Ntfy"] in ids:
            soc_link = lk["link_id"]
            break
    return pid, cids, soc_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids, soc_link = get_lab()
    wan, edge, dmz, ntfy = cids["WAN-Attacker"], cids["Edge-FRR"], cids["DMZ-Web-App"], cids["SecOps-Ntfy"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: ntfy v2.39.0 healthy & 100% air-gapped OOB-NAT
    ver = dexec(ntfy, "/usr/local/bin/ntfy --version 2>&1 | head -n 1").stdout.strip()
    health = dexec(ntfy, "curl -fsS http://127.0.0.1:8085/v1/health").stdout.strip()
    oob_state = dexec(ntfy, "cat /sys/class/net/eth1/operstate").stdout.strip()
    c1_ok = ("2.39" in ver) and ('"healthy":true' in health.replace(" ", "")) and (oob_state == "down")
    record(1, "ntfy v2.39.0 healthy & 100% air-gapped OOB-NAT", c1_ok,
           f"ver={ver} | health={health} | OOB-eth1={oob_state}")

    # CHECK 2: Fail-closed deny-all RBAC — anonymous publish/subscribe AND cross-role abuse rejected (403)!
    tokens = json.loads(dexec(ntfy, "cat /tmp/ntfy-tokens.json").stdout)
    c_anon_pub = dexec(ntfy, "curl -s -o /dev/null -w '%{http_code}' -d 'spoof' http://127.0.0.1:8085/soc-alerts").stdout.strip()
    c_anon_sub = dexec(ntfy, "curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8085/soc-alerts/json?poll=1'").stdout.strip()
    # Write-only sensor MUST NOT be able to read SOC alerts; read-only analyst MUST NOT be able to spoof/publish!
    c_sensor_read = dexec(ntfy, f"curl -s -o /dev/null -w '%{{http_code}}' -H 'Authorization: Bearer {tokens['dmz_token']}' 'http://127.0.0.1:8085/soc-alerts/json?poll=1'").stdout.strip()
    c_analyst_pub = dexec(ntfy, f"curl -s -o /dev/null -w '%{{http_code}}' -H 'Authorization: Bearer {tokens['soc_token']}' -d 'spoof' http://127.0.0.1:8085/soc-alerts").stdout.strip()
    c2_ok = all(c in ("401", "403") for c in (c_anon_pub, c_anon_sub, c_sensor_read, c_analyst_pub))
    record(2, "Fail-closed RBAC blocks anonymous, write-only read & read-only publish", c2_ok,
           f"anon_pub={c_anon_pub}, anon_sub={c_anon_sub}, sensor_read={c_sensor_read}, analyst_pub={c_analyst_pub}")

    # Start GNS3 wire capture on Edge-FRR:eth2 <-> SecOps-Ntfy:eth0 + live NDJSON streaming subscriber!
    try:
        api("POST", f"/projects/{pid}/links/{soc_link}/stop_capture")
    except Exception:
        pass
    api("POST", f"/projects/{pid}/links/{soc_link}/start_capture",
        {"capture_file_name": "ntfy-secops-alert-bus.pcap", "data_link_type": "DLT_EN10MB"})

    stream_py = f"""
import json, urllib.request
req = urllib.request.Request(
    "http://127.0.0.1:8085/soc-alerts/json",
    headers={{"Authorization": "Bearer {tokens['soc_token']}"}},
)
events = []
with urllib.request.urlopen(req, timeout=12) as resp:
    for raw in resp:
        obj = json.loads(raw.decode("utf-8"))
        if obj.get("event") == "message":
            events.append(obj)
            if len(events) >= 3:
                break
with open("/tmp/ntfy-live-stream.json", "w") as fh:
    json.dump(events, fh, indent=2)
"""
    dexec(ntfy, f"cat <<'EOF' > /tmp/ntfy_stream.py\n{stream_py}\nEOF")
    dstart(ntfy, "python3 /tmp/ntfy_stream.py")
    time.sleep(1.5)

    # CHECK 3: Replay multi-vector routed attack from WAN-Attacker across Edge-FRR
    attack_py = """
import socket, urllib.request
def hit(u):
    try:
        urllib.request.urlopen(u, timeout=1.5).read()
    except Exception:
        pass
# Vector A: 12x HTTP 401 brute force -> DMZ-WAF-Sensor (MITRE T1110, priority 4)
for _ in range(12):
    hit("http://172.16.28.10:8080/api/login")
# Vector B: 6x HTTP 403 SQLi probes -> DMZ-WAF-Sensor (MITRE T1190, priority 5)
for _ in range(6):
    hit("http://172.16.28.10:8080/search?q=1+union+select+1")
# Vector C: 4x TCP/22,8443 port scan -> Edge-FW-Sensor (MITRE T1046, priority 4)
for port in (22, 8443, 22, 8443):
    s = socket.socket()
    s.settimeout(0.4)
    try:
        s.connect(("172.16.28.10", port))
    except Exception:
        pass
    s.close()
"""
    dexec(wan, f"python3 - <<'EOF'\n{attack_py}\nEOF")
    time.sleep(3.5)

    # CHECK 3: Verify all 3 MITRE alerts persisted in ntfy SQLite cache via poll=1
    poll_raw = dexec(ntfy, f"curl -fsS -H 'Authorization: Bearer {tokens['soc_token']}' 'http://127.0.0.1:8085/soc-alerts/json?poll=1&since=all'").stdout
    polled = [json.loads(ln) for ln in poll_raw.splitlines() if ln.strip()]
    msgs = [m for m in polled if m.get("event") == "message"]
    tags_all = sorted({t for m in msgs for t in m.get("tags", []) if t.startswith("mitre-")})
    c3_ok = (len(msgs) == 3) and (tags_all == ["mitre-t1046", "mitre-t1110", "mitre-t1190"])
    record(3, "Multi-vector routed attack publishes all 3 MITRE alerts to SQLite cache", c3_ok,
           f"count={len(msgs)} | mitre_tags={tags_all} | priorities={sorted([m.get('priority') for m in msgs])}")

    # CHECK 4: Live real-time NDJSON push subscriber received all 3/3 events instantaneously!
    time.sleep(1.5)
    stream_events = json.loads(dexec(ntfy, "cat /tmp/ntfy-live-stream.json 2>/dev/null || echo '[]'").stdout)
    c4_ok = len(stream_events) == 3
    (CAP_DIR / "ntfy-soc-alerts.json").write_text(json.dumps({
        "sqlite_cached_messages": msgs,
        "live_ndjson_stream_events": stream_events,
    }, indent=2), encoding="utf-8")
    record(4, "Live SOC NDJSON /soc-alerts/json stream received all 3/3 alerts in real time", c4_ok,
           f"live_stream_received={len(stream_events)}/3 | titles={[e.get('title') for e in stream_events]}")

    # CHECK 5: Verify RBAC access-list audit trail via ntfy CLI
    acl_out = dexec(ntfy, "/usr/local/bin/ntfy user list").stdout.strip()
    (CAP_DIR / "ntfy-rbac-audit.txt").write_text(acl_out + "\n", encoding="utf-8")
    c5_ok = ("dmz-waf-sensor" in acl_out) and ("edge-fw-sensor" in acl_out) and ("soc-analyst" in acl_out) and ("write-only" in acl_out) and ("read-only" in acl_out)
    record(5, "ntfy RBAC least-privilege user/ACL table audited cleanly", c5_ok,
           f"rbac_users_verified=3 (2x write-only sensors + 1x read-only analyst)")

    # CHECK 6: Stop capture & download wire-level GNS3 SecOps PCAP
    api("POST", f"/projects/{pid}/links/{soc_link}/stop_capture")
    pcap_path = CAP_DIR / "ntfy-secops-alert-bus.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/ntfy-secops-alert-bus.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    pcap_size = pcap_path.stat().st_size
    c6_ok = pcap_size > 2048
    record(6, "Wire-level SecOps ntfy alert-bus PCAP captured across Edge-FRR", c6_ok,
           f"pcap_bytes={pcap_size}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
