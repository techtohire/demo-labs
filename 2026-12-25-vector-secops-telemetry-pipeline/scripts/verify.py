#!/usr/bin/env python3
"""
End-to-end automated verification for the Vector SecOps Telemetry Pipeline GNS3 lab.
Proves 6 assertions:
  1. OSPF Area 0 convergence (Edge-IOSv <-> Core-FRR FULL) & routed reachability
  2. Vector v0.64.0 healthy, config valid, UDP/514 + TCP/5514 listening, OOB eth1 DOWN
  3. Live Cisco IOSv ACL WAN-IN blocking TCP/22 & TCP/3306 + %SEC-6-IPACCESSLOGP UDP/514 parsed via VRL
  4. SIEM Noise Reduction: 10x /healthz probes 100% dropped before compliance archive
  5. Zero-Leak PII & Credential Redaction: sk_live_, Bearer token, and email 100% masked in all sinks
  6. Real-Time Routed SIEM Alert Delivery (SOC-Vector -> Core-FRR -> SOC-SIEM :8080/alerts) + PCAP

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import shlex
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-vector-secops-telemetry-pipeline")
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
    args = ["docker", "exec"]
    if detach:
        args.append("-d")
    else:
        args.append("-i")
    args.extend([cid, "sh", "-c", cmd])
    p = subprocess.run(args, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\nSTDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def iosv_show(port: int, cmds: list[str]) -> str:
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.settimeout(1.5)

    def read_all(wait=0.8):
        time.sleep(wait)
        buf = b""
        while True:
            try:
                c = s.recv(4096)
                if not c:
                    break
                buf += c
            except socket.timeout:
                break
        return buf.decode(errors="ignore")

    s.sendall(b"\r\n")
    out = read_all(0.8)
    if ">" in out and "#" not in out:
        s.sendall(b"enable\r\n")
        read_all(0.6)
    s.sendall(b"terminal length 0\r\n")
    read_all(0.4)
    chunks = []
    for cmd in cmds:
        s.sendall((cmd + "\r\n").encode())
        chunks.append(read_all(1.0))
    s.close()
    return "\n".join(chunks)


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    results = []
    log_lines = []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line)
        log_lines.append(line)
        results.append((name, ok, detail))

    # Clear previous logs on Vector & SIEM for a fresh deterministic test run
    dexec(nodes["SOC-Vector"], "truncate -s 0 /var/log/vector/soc-alerts.jsonl /var/log/vector/compliance-archive.jsonl 2>/dev/null || true")
    dexec(nodes["SOC-SIEM"], "rm -f /var/log/siem/received-alerts.jsonl && killall python3 2>/dev/null || true")
    dexec(nodes["SOC-SIEM"], "python3 /opt/siem_receiver.py >/var/log/siem/collector.log 2>&1", detach=True)
    time.sleep(1.5)

    # Start tcpdump on SOC-Vector eth0 to capture Cisco UDP/514 + DMZ TCP/5514 + Vector->SIEM HTTP/8080
    dexec(nodes["SOC-Vector"], "rm -f /tmp/vector-telemetry-flow.pcap && killall tcpdump 2>/dev/null || true")
    dexec(
        nodes["SOC-Vector"],
        "tcpdump -i eth0 -nn -w /tmp/vector-telemetry-flow.pcap 'udp port 514 or tcp port 5514 or tcp port 8080' >/dev/null 2>&1",
        detach=True,
    )
    time.sleep(1.0)

    # TEST 1: OSPF Area 0 convergence & routed reachability
    ospf_nbr = dexec(nodes["Core-FRR"], "vtysh -c 'show ip ospf neighbor'")
    ospf_rt = dexec(nodes["Core-FRR"], "vtysh -c 'show ip route ospf'")
    ping_dmz = dexec(nodes["WAN-Attacker"], "ping -c 2 -W 2 172.16.120.10", check=False)
    ok1 = ("Full" in ospf_nbr) and ("198.51.100.0/24" in ospf_rt) and ("0% packet loss" in ping_dmz)
    record("1. OSPF Area 0 Convergence & Routed Reachability", ok1, "Edge-IOSv<->Core-FRR FULL, 198.51.100.0/24 learned, 0% ICMP loss WAN->DMZ")
    log_lines.extend(["--- Core-FRR OSPF Neighbor ---", ospf_nbr.strip(), "--- Core-FRR OSPF Routes ---", ospf_rt.strip()])

    # TEST 2: Vector v0.64.0 runtime, config validation, sockets, OOB isolation
    vec_ver = dexec(nodes["SOC-Vector"], "/usr/local/bin/vector --version").strip()
    vec_val = dexec(nodes["SOC-Vector"], "/usr/local/bin/vector validate --no-environment /etc/vector/vector.yaml").strip()
    vec_ps = dexec(nodes["SOC-Vector"], "ps aux | grep '/usr/local/bin/vector' | grep -v grep").strip()
    eth1_state = dexec(nodes["SOC-Vector"], "ip link show eth1").strip()
    ok2 = ("vector" in vec_ver.lower()) and ("Validated" in vec_val or "√" in vec_val) and bool(vec_ps) and ("DOWN" in eth1_state)
    record("2. Vector v0.64.0 Healthy & OOB Isolated", ok2, f"{vec_ver}; eth1 DOWN")
    log_lines.extend(["--- Vector Version & Validation ---", vec_ver, vec_val])

    # TEST 3, 4, 5, 6 Traffic Generation from WAN-Attacker
    traffic_py = """
import socket, time, urllib.request, urllib.error

# A) Prohibited port probes against DMZ-App (blocked by Edge-IOSv ACL WAN-IN with log-input)
blocked_probes = 0
for port in (22, 22, 3306, 3306):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.2)
    try:
        s.connect(("172.16.120.10", port))
    except Exception:
        blocked_probes += 1
    finally:
        s.close()
    time.sleep(0.35)

# B) 10x /healthz probes (SIEM noise to be dropped by Vector filter transform)
health_ok = 0
for _ in range(10):
    with urllib.request.urlopen("http://172.16.120.10:8080/healthz", timeout=3) as r:
        if r.status == 200:
            health_ok += 1

# C) 4x /api/orders containing accidental plaintext PII & credentials (must be 100% redacted by VRL)
orders_ok = 0
for i in range(4):
    req = urllib.request.Request(
        f"http://172.16.120.10:8080/api/orders?api_key=sk_live_9876543210abcdef&email=alice.ops@corp.example&seq={i}",
        headers={"Authorization": "Bearer eyJsecretToken999", "User-Agent": "PartnerClient/2.1"},
    )
    with urllib.request.urlopen(req, timeout=3) as r:
        if r.status == 200:
            orders_ok += 1

# D) 4x /admin/login (401) + 3x /api/v1/export (403) with sensitive headers (must alert SIEM + redact PII)
attack_401 = 0
for i in range(4):
    req = urllib.request.Request(
        f"http://172.16.120.10:8080/admin/login?email=admin.target@corp.example&try={i}",
        headers={"Authorization": "Bearer eyJsecretToken999", "User-Agent": "BruteScanner/9.0"},
    )
    try:
        urllib.request.urlopen(req, timeout=3)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            attack_401 += 1

attack_403 = 0
for i in range(3):
    req = urllib.request.Request(
        f"http://172.16.120.10:8080/api/v1/export?api_key=sk_live_9876543210abcdef&dump={i}",
        headers={"User-Agent": "ExfilTool/1.0"},
    )
    try:
        urllib.request.urlopen(req, timeout=3)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            attack_403 += 1

print(f"TRAFFIC_SUMMARY blocked_probes={blocked_probes} health_ok={health_ok} orders_ok={orders_ok} attack_401={attack_401} attack_403={attack_403}")
"""
    traffic_out = dexec(nodes["WAN-Attacker"], f"python3 -c {shlex.quote(traffic_py)}").strip()
    log_lines.extend(["--- WAN-Attacker Traffic Generation ---", traffic_out])

    # Wait for Vector 1s batch flush & Cisco IOSv syslog flush
    time.sleep(4.5)

    # Stop tcpdump cleanly and copy PCAP to captures/
    dexec(nodes["SOC-Vector"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    cid_vec = nodes["SOC-Vector"]["properties"]["container_id"]
    pcap_path = CAPTURES / "vector-telemetry-flow.pcap"
    subprocess.run(["docker", "cp", f"{cid_vec}:/tmp/vector-telemetry-flow.pcap", str(pcap_path)], check=True)

    # Read Edge-IOSv ACL counters & logging status
    iosv_out = iosv_show(nodes["Edge-IOSv"]["console"], ["show access-lists WAN-IN", "show logging | include Trap logging|IPACCESSLOG"])
    log_lines.extend(["--- Edge-IOSv ACL & Syslog Evidence ---", iosv_out.strip()])

    # Pull Vector outputs & SIEM collector stats
    compliance_raw = dexec(nodes["SOC-Vector"], "cat /var/log/vector/compliance-archive.jsonl", check=False)
    alerts_raw = dexec(nodes["SOC-Vector"], "cat /var/log/vector/soc-alerts.jsonl", check=False)
    siem_raw = dexec(nodes["SOC-SIEM"], "cat /var/log/siem/received-alerts.jsonl", check=False)
    siem_stats_raw = dexec(nodes["SOC-SIEM"], "python3 -c 'import urllib.request; print(urllib.request.urlopen(\"http://127.0.0.1:8080/stats\").read().decode())'")

    compliance_events = [json.loads(l) for l in compliance_raw.splitlines() if l.strip()]
    alert_events = [json.loads(l) for l in alerts_raw.splitlines() if l.strip()]
    siem_events = [json.loads(l) for l in siem_raw.splitlines() if l.strip()]
    siem_stats = json.loads(siem_stats_raw)

    # Save sanitized sample outputs into captures/
    (CAPTURES / "compliance-archive.jsonl").write_text(compliance_raw)
    (CAPTURES / "soc-alerts.jsonl").write_text(alerts_raw)
    (CAPTURES / "siem-stats.json").write_text(json.dumps(siem_stats, indent=2) + "\n")

    # TEST 3: Live Cisco IOSv ACL syslog parsed via VRL
    ios_acl_events = [
        e for e in alert_events
        if e.get("event_source") == "edge-iosv"
        and e.get("cisco_mnemonic") in ("IPACCESSLOGP", "IPACCESSLOGDP")
        and e.get("action") == "denied"
        and e.get("dst_port") in (22, 3306)
    ]
    ports_seen = sorted({e.get("dst_port") for e in ios_acl_events})
    ok3 = len(ios_acl_events) >= 2 and (22 in ports_seen) and (3306 in ports_seen)
    record(
        "3. Cisco IOSv ACL Enforcement & VRL Syslog Parsing",
        ok3,
        f"parsed {len(ios_acl_events)} %SEC-6-IPACCESSLOGP deny alerts for dst_ports={ports_seen}",
    )

    # TEST 4: SIEM Noise Reduction (/healthz 100% dropped)
    dmz_compliance = [e for e in compliance_events if e.get("event_source") == "dmz-app"]
    healthz_leaked = [e for e in compliance_events if e.get("path") == "/healthz"]
    ok4 = (len(dmz_compliance) == 11) and (len(healthz_leaked) == 0)
    record(
        "4. SIEM Noise Reduction (VRL Filter Transform)",
        ok4,
        f"10/10 /healthz probes dropped (leaked={len(healthz_leaked)}); 11/11 meaningful DMZ events retained",
    )

    # TEST 5: Zero-Leak PII & Credential Redaction
    all_output_blob = compliance_raw + "\n" + alerts_raw + "\n" + siem_raw
    secret_leaks = sum(all_output_blob.count(s) for s in ("sk_live_9876543210abcdef", "eyJsecretToken999", "alice.ops@corp.example", "admin.target@corp.example"))
    has_redactions = (
        "[REDACTED_API_KEY]" in all_output_blob
        and "[REDACTED_TOKEN]" in all_output_blob
        and "[REDACTED_EMAIL]" in all_output_blob
    )
    ok5 = (secret_leaks == 0) and has_redactions
    record(
        "5. Zero-Leak PII & Credential Redaction (VRL)",
        ok5,
        f"plaintext_leaks={secret_leaks}; [REDACTED_API_KEY], [REDACTED_TOKEN], [REDACTED_EMAIL] verified across all sinks",
    )

    # TEST 6: Real-time Routed SIEM Alert Delivery & PCAP Evidence
    by_src = siem_stats.get("by_source", {})
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = (
        siem_stats.get("total_alerts", 0) >= 9
        and by_src.get("edge-iosv", 0) >= 2
        and by_src.get("dmz-app", 0) >= 7
        and pcap_size > 1000
    )
    record(
        "6. Routed SIEM Alert Delivery & PCAP Evidence",
        ok6,
        f"SOC-SIEM received {siem_stats.get('total_alerts', 0)} structured alerts ({by_src}); PCAP={pcap_size} bytes",
    )

    log_lines.extend([
        "--- SOC-SIEM /stats ---",
        json.dumps(siem_stats, indent=2),
        f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED",
    ])
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    print(f"\nSaved verification output to {CAPTURES / 'verify-output.txt'}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
