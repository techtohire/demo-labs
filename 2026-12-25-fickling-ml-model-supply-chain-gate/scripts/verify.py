#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for trailofbits/fickling AI Model Security Gate Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-fickling-ml-model-supply-chain-gate")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    train = nodes["ML-Train-Pipeline"]
    fw = nodes["Edge-FRR-FW"]
    gate = nodes["Model-Gate-Registry"]
    wan = nodes["WAN-Attacker"]

    results = []
    lines = ["=== Trail of Bits Fickling AI/ML Model Supply-Chain Gate Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    dexec(fw, "rm -f /tmp/fickling-gate.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/fickling-gate.pcap 'tcp port 8080 or host 10.87.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Edge-FRR-FW drops WAN-Attacker :8080 & health check confirms Fickling zero-exec scanner active
    rc_wan, _ = dexec(wan, "nc -z -w 2 172.16.87.10 8080")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    _, health_raw = dexec(train, "curl -sS http://172.16.87.10:8080/health")
    health = json.loads(health_raw)
    t1_ok = (rc_wan != 0) and (drop_pkts >= 1) and (health.get("zero_exec_analysis") is True)
    record("T1_WAN_DROPPED_AND_FICKLING_HEALTH", t1_ok, f"wan_rc={rc_wan}, fw_drop_pkts={drop_pkts}, scanner={health.get('scanner')}")

    # T2: Unauthenticated model upload rejected with HTTP 401
    _, unauth_raw = dexec(train, "python3 /usr/local/bin/submit_models.py unauth")
    unauth = json.loads(unauth_raw)
    t2_ok = unauth.get("http") == 401
    record("T2_UNAUTH_MODEL_UPLOAD_REJECTED_401", t2_ok, f"unauth_http={unauth.get('http')}")

    # T3: Poisoned __reduce__ os.system ML pickle blocked with HTTP 403 DENIED (LIKELY_OVERTLY_MALICIOUS) without executing!
    _, pois_raw = dexec(train, "python3 /usr/local/bin/submit_models.py poisoned")
    pois = json.loads(pois_raw)
    pb = pois.get("body", {})
    t3_ok = (pois.get("http") == 403) and (pb.get("decision") == "DENIED") and ("MALICIOUS" in pb.get("severity", ""))
    record("T3_POISONED_PICKLE_RCE_BLOCKED_403", t3_ok, f"http={pois.get('http')}, severity={pb.get('severity')}, decision={pb.get('decision')}")

    # T4: Clean safe ML weights checkpoint approved with HTTP 200 APPROVED (LIKELY_SAFE) + SHA-256 digest
    _, clean_raw = dexec(train, "python3 /usr/local/bin/submit_models.py clean")
    clean = json.loads(clean_raw)
    cb = clean.get("body", {})
    sha = cb.get("sha256", "")
    t4_ok = (clean.get("http") == 200) and (cb.get("decision") == "APPROVED") and (cb.get("severity") == "LIKELY_SAFE") and (len(sha) == 64)
    record("T4_CLEAN_ML_MODEL_APPROVED_200", t4_ok, f"http={clean.get('http')}, severity={cb.get('severity')}, sha256={sha[:16]}...")

    # T5: Append-only audit ledger proves exact 1 DENIED (poisoned), 1 APPROVED (clean), 0 WAN forgeries
    _, led_raw = dexec(train, "python3 /usr/local/bin/submit_models.py ledger")
    led = json.loads(led_raw)
    (CAP_DIR / "fickling-gate-ledger.json").write_text(json.dumps(led, indent=2) + "\n")
    entries = led.get("entries", [])
    denied = sum(1 for e in entries if e.get("decision") == "DENIED")
    approved = sum(1 for e in entries if e.get("decision") == "APPROVED")
    wan_forgeries = sum(1 for e in entries if e.get("src") == "10.87.30.10")
    t5_ok = (len(entries) == 2) and (denied == 1) and (approved == 1) and (wan_forgeries == 0)
    record("T5_AUDIT_LEDGER_ZERO_WAN_FORGERY", t5_ok, f"entries={len(entries)}, denied={denied}, approved={approved}, wan_forgeries={wan_forgeries}")

    # T6: Wire PCAP proof on Edge-FRR-FW eth1 (routed model scan traffic, 0 WAN packets)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "fickling-gate.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/fickling-gate.pcap", str(pcap_path)], check=True)
    _, tcp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/fickling-gate.pcap 'tcp port 8080' 2>/dev/null | wc -l")
    _, wan_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/fickling-gate.pcap 'host 10.87.30.10' 2>/dev/null | wc -l")
    tcp_pkts = int(tcp_pkts_s.strip() or "0")
    wan_pkts = int(wan_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    t6_ok = (len(raw_pcap) > 1500) and (tcp_pkts >= 20) and (wan_pkts == 0)
    record("T6_WIRE_PCAP_ML_GATE_ZERO_WAN", t6_ok, f"pcap_bytes={len(raw_pcap)}, tcp_8080_pkts={tcp_pkts}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
