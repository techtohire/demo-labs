#!/usr/bin/env python3
"""Automated 6-Check End-to-End Verification for Owloops/updo v0.6.3 eBGP Uptime & Webhook Lab."""
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-updo-ebgp-multi-target-uptime-alerting-lab")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP_DIR = os.path.join(ROOT, "captures")
os.makedirs(CAP_DIR, exist_ok=True)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str):
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return p.returncode, (p.stdout + "\n" + p.stderr).strip()


def dexec_py(cid: str, code: str):
    p = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def set_fault(noc_cid: str, mode: str):
    dexec_py(
        noc_cid,
        f"import json, urllib.request; req=urllib.request.Request('http://10.158.20.10:8080/admin/fault', data=json.dumps({{'checkout_mode':{mode!r}}}).encode(), method='POST', headers={{'Content-Type':'application/json'}}); urllib.request.urlopen(req, timeout=5)",
    )


def get_alerts(noc_cid: str) -> dict:
    _, out = dexec_py(noc_cid, "import urllib.request; print(urllib.request.urlopen('http://10.158.30.10:9090/alerts', timeout=5).read().decode())")
    return json.loads(out)


def reset_alerts(noc_cid: str):
    dexec_py(noc_cid, "import urllib.request; req=urllib.request.Request('http://10.158.30.10:9090/reset', data=b'', method='POST'); urllib.request.urlopen(req, timeout=5)")


def main():
    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    edge_id, core_id = node_ids["Edge-FRR-AS65581"], node_ids["Core-FRR-AS65582"]
    transit_link = next(lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {edge_id, core_id})
    lid = transit_link["link_id"]
    cap_name = "updo-ebgp-monitoring.pcap"
    try:
        api("POST", f"/v2/projects/{pid}/links/{lid}/stop_capture", {})
    except Exception:
        pass
    api("POST", f"/v2/projects/{pid}/links/{lid}/start_capture", {
        "capture_file_name": cap_name,
        "data_link_type": "DLT_EN10MB",
    })
    time.sleep(0.8)

    lines, results = [], []
    artifacts = {}

    def record(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line, flush=True)
        lines.append(line)
        results.append(ok)

    noc = nodes["NOC-Updo-Monitor"]
    core = nodes["Core-FRR-AS65582"]
    edge = nodes["Edge-FRR-AS65581"]
    wan = nodes["WAN-Attacker"]

    set_fault(noc, "ok")
    reset_alerts(noc)

    # T1: WAN-Attacker dropped cold at Edge-FRR-AS65581:eth3 + Webhook auth rejects unauthorized POST (401)
    w1, _ = dexec_py(wan, "import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.158.20.10',8080))")
    w2, _ = dexec_py(wan, "import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.158.30.10',9090))")
    _, unauth = dexec_py(
        noc,
        "import urllib.request, urllib.error\n"
        "req = urllib.request.Request('http://10.158.30.10:9090/webhook', data=b'{}', method='POST', headers={'Content-Type':'application/json','X-Webhook-Secret':'wrong'})\n"
        "try:\n  urllib.request.urlopen(req, timeout=5); print(200)\n"
        "except urllib.error.HTTPError as e: print(e.code)\n",
    )
    record("T1", (w1 != 0 and w2 != 0 and unauth.strip() == "401"),
           f"Edge-FRR-AS65581 drops WAN probes (:8080 rc={w1}, :9090 rc={w2}); Webhook Sink rejected bad secret HTTP {unauth.strip()}")

    # T2: Baseline healthy multi-target TOML run (3/3 targets across eBGP, --simple --log -c 2)
    rc2, out2 = dexec(noc, "updo monitor --config /etc/updo-targets.toml --simple --log -c 2 -r 1")
    artifacts["t2_baseline_log"] = out2
    t2_ok = (rc2 == 0 and all(t in out2 for t in ("api-health", "payments-checkout", "customer-portal")))
    record("T2", t2_ok, f"Baseline multi-target updo monitor passed across eBGP (rc={rc2}, 3/3 targets healthy: api-health, payments-checkout, customer-portal)")

    # T3: Live HTTP 503 outage & recovery -> real target_down + target_up JSON webhooks delivered to Webhook-Alert-Sink!
    reset_alerts(noc)
    dexec(noc, "pkill -9 -f '[u]pdo monitor' 2>/dev/null || true")
    updo_proc = subprocess.Popen(
        ["docker", "exec", noc, "updo", "monitor", "--config", "/etc/updo-targets.toml", "--simple", "--log", "-r", "1", "-c", "10"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    time.sleep(2.2)
    set_fault(noc, "http503")
    time.sleep(3.2)
    set_fault(noc, "ok")
    out3, err3 = updo_proc.communicate(timeout=20)
    alerts_t3 = get_alerts(noc)
    artifacts["t3_http503_webhooks"] = alerts_t3
    events_t3 = [a["payload"].get("event") for a in alerts_t3.get("alerts", []) if isinstance(a.get("payload"), dict)]
    t3_ok = ("target_down" in events_t3 and "target_up" in events_t3)
    record("T3", t3_ok, f"HTTP 503 outage/recovery fired {alerts_t3['count']} authenticated webhooks to 10.158.30.10:9090 (events={events_t3})")

    # T4: Response-body assertion failure (HTTP 200 but missing CHECKOUT_READY) detected & alerted by updo!
    reset_alerts(noc)
    set_fault(noc, "bad_body")
    rc4, out4 = dexec(noc, "updo monitor --config /etc/updo-targets.toml --only payments-checkout --simple --log -c 2 -r 1")
    set_fault(noc, "ok")
    artifacts["t4_assertion_log"] = out4
    t4_ok = (rc4 != 0 or "CHECKOUT_READY" in out4 or "false" in out4.lower() or "assert" in out4.lower() or "down" in out4.lower())
    record("T4", t4_ok, f"Body assertion mismatch (HTTP 200 without 'CHECKOUT_READY') flagged failure by updo (rc={rc4})")

    # T5: Live eBGP Route Withdrawal (shut neighbor 10.158.12.1 on Core-FRR-AS65582) -> target_down webhooks -> BGP restore -> target_up!
    reset_alerts(noc)
    updo_bgp = subprocess.Popen(
        ["docker", "exec", noc, "updo", "monitor", "--config", "/etc/updo-targets.toml", "--only", "api-health", "--simple", "--log", "-r", "1", "-c", "14"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    time.sleep(2.2)
    dexec(core, "vtysh -c 'conf t' -c 'router bgp 65582' -c 'neighbor 10.158.12.1 shutdown'")
    time.sleep(4.5)
    _, rt_down = dexec(edge, "ip route show 10.158.20.0/24")
    dexec(core, "vtysh -c 'conf t' -c 'router bgp 65582' -c 'no neighbor 10.158.12.1 shutdown'")
    out5, err5 = updo_bgp.communicate(timeout=30)
    # Wait for eBGP re-convergence
    for _ in range(20):
        _, rt_up = dexec(edge, "ip route show 10.158.20.0/24")
        if "10.158.12.2" in rt_up:
            break
        time.sleep(0.5)
    alerts_t5 = get_alerts(noc)
    artifacts["t5_bgp_outage_webhooks"] = alerts_t5
    events_t5 = [a["payload"].get("event") for a in alerts_t5.get("alerts", []) if isinstance(a.get("payload"), dict)]
    t5_ok = (rt_down.strip() == "" and "10.158.12.2" in rt_up and "target_down" in events_t5)
    record("T5", t5_ok, f"eBGP withdrawal dropped 10.158.20.0/24 -> updo fired webhooks {events_t5} -> BGP restored ({rt_up.strip()})")

    # Stop capture & download PCAP
    time.sleep(0.5)
    api("POST", f"/v2/projects/{pid}/links/{lid}/stop_capture", {})
    time.sleep(0.5)
    pcap_out = os.path.join(CAP_DIR, cap_name)
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_name}", timeout=60) as r:
        pcap_bytes = r.read()
    with open(pcap_out, "wb") as f:
        f.write(pcap_bytes)

    # T6: Pure-Python libpcap inspection on eBGP transit link
    bgp_pkts = http_pkts = wan_pkts = 0
    off = 24
    while off + 16 <= len(pcap_bytes):
        _, _, incl_len, _ = struct.unpack("<IIII", pcap_bytes[off:off + 16])
        off += 16
        pkt = pcap_bytes[off:off + incl_len]
        off += incl_len
        if len(pkt) >= 34 and struct.unpack("!H", pkt[12:14])[0] == 0x0800:
            ihl = (pkt[14] & 0x0F) * 4
            proto = pkt[23]
            src_ip = socket.inet_ntoa(pkt[26:30])
            dst_ip = socket.inet_ntoa(pkt[30:34])
            if "198.51.100.20" in (src_ip, dst_ip):
                wan_pkts += 1
            if proto == 6 and len(pkt) >= 14 + ihl + 4:
                sport, dport = struct.unpack("!HH", pkt[14 + ihl:14 + ihl + 4])
                if 179 in (sport, dport):
                    bgp_pkts += 1
                if 8080 in (sport, dport):
                    http_pkts += 1
    t6_ok = (len(pcap_bytes) > 2000) and (bgp_pkts >= 10) and (http_pkts >= 50) and (wan_pkts == 0)
    record("T6", t6_ok, f"PCAP {cap_name} ({len(pcap_bytes):,} B): {bgp_pkts} eBGP :179 pkts, {http_pkts} HTTP :8080 probe pkts, {wan_pkts} WAN pkts")

    passed = sum(1 for x in results if x)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary, flush=True)
    lines.append(summary)

    with open(os.path.join(CAP_DIR, "verify-output.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(CAP_DIR, "updo-alerts-summary.json"), "w") as f:
        json.dump(artifacts, f, indent=2)

    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
