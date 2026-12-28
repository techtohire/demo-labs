#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for carlmontanari/scrapli Multi-Router eBGP Audit Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-scrapli-async-multirouter-bgp-audit")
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

    ctrl = nodes["Scrapli-Controller"]
    fw = nodes["Mgmt-FRR-FW"]
    r1 = nodes["Core-R1"]
    r2 = nodes["Core-R2"]
    corp = nodes["Corp-User"]

    results = []
    lines = ["=== Scrapli Multi-Router eBGP Audit & Drift Remediation Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    # Start live wire capture on Mgmt-FRR-FW eth1 (Mgmt-Switch segment)
    dexec(fw, "rm -f /tmp/scrapli-ssh.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/scrapli-ssh.pcap 'tcp port 22 or host 10.84.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Mgmt-FRR-FW drops Corp-User (10.84.30.10) SSH probes to Core-R1 & Core-R2
    rc1, _ = dexec(corp, "nc -z -w 2 172.16.84.11 22")
    rc2, _ = dexec(corp, "nc -z -w 2 172.16.84.12 22")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    t1_ok = (rc1 != 0) and (rc2 != 0) and (drop_pkts >= 2)
    record("T1_FW_BLOCKS_CORP_USER_SSH", t1_ok, f"corp_r1_rc={rc1}, corp_r2_rc={rc2}, fw_drop_pkts={drop_pkts}")

    # T2: Scrapli auth_strict_key=True rejects unpinned host keys (MITM protection)
    _, mitm_raw = dexec(ctrl, "python3 /usr/local/bin/scrapli_audit.py mitm_test")
    mitm = json.loads(mitm_raw)
    t2_ok = mitm.get("blocked") is True
    record("T2_SCRAPLI_STRICT_HOSTKEY_MITM_GUARD", t2_ok, f"unpinned_blocked={mitm.get('blocked')}, err={mitm.get('error', '')[:70]}")

    # T3: Concurrent Scrapli baseline eBGP audit across Core-R1 & Core-R2 (poll up to 15s for eBGP Established)
    base = None
    for _ in range(8):
        rc_b, base_raw = dexec(ctrl, "python3 /usr/local/bin/scrapli_audit.py audit")
        if rc_b == 0:
            base = json.loads(base_raw)
            if base.get("all_compliant"):
                break
        time.sleep(2.0)
    (CAP_DIR / "baseline-audit.json").write_text(json.dumps(base, indent=2) + "\n")
    t3_ok = bool(base and base.get("all_compliant") and len(base.get("routers", [])) == 2)
    states = {r["router"]: (r["bgp_state"], r["prefix_present"]) for r in (base or {}).get("routers", [])}
    record("T3_SCRAPLI_PARALLEL_BASELINE_BGP_AUDIT", t3_ok, f"all_compliant={base.get('all_compliant') if base else False}, states={states}")

    # T4: Inject eBGP drift on Core-R2 (shutdown peer & withdraw 10.84.222.0/24) and confirm Scrapli catches it
    dexec(
        r2,
        'vtysh -c "configure terminal" -c "router bgp 65102" '
        '-c "neighbor 10.84.100.1 shutdown" '
        '-c "address-family ipv4 unicast" -c "no network 10.84.222.0/24" -c "end"',
    )
    time.sleep(2.0)
    _, drift_raw = dexec(ctrl, "python3 /usr/local/bin/scrapli_audit.py audit")
    drift = json.loads(drift_raw)
    (CAP_DIR / "drift-audit.json").write_text(json.dumps(drift, indent=2) + "\n")
    dstates = {r["router"]: (r["bgp_state"], r["prefix_present"]) for r in drift.get("routers", [])}
    t4_ok = (drift.get("all_compliant") is False) and any(not r["compliant"] for r in drift.get("routers", []))
    record("T4_DRIFT_INJECTION_DETECTED_BY_SCRAPLI", t4_ok, f"all_compliant={drift.get('all_compliant')}, states={dstates}")

    # T5: Scrapli pushes automated remediation over pinned SSHv2 & verifies full eBGP convergence
    _, rem_raw = dexec(ctrl, "python3 /usr/local/bin/scrapli_audit.py remediate")
    rem = json.loads(rem_raw)
    restored = None
    for _ in range(10):
        time.sleep(2.0)
        rc_r, rest_raw = dexec(ctrl, "python3 /usr/local/bin/scrapli_audit.py audit")
        if rc_r == 0:
            restored = json.loads(rest_raw)
            if restored.get("all_compliant"):
                break
    (CAP_DIR / "remediated-audit.json").write_text(json.dumps(restored, indent=2) + "\n")
    rstates = {r["router"]: (r["bgp_state"], r["prefix_present"]) for r in (restored or {}).get("routers", [])}
    t5_ok = (rem.get("failed") is False) and bool(restored and restored.get("all_compliant"))
    record("T5_SCRAPLI_AUTOMATED_REMEDIATION_RESTORES_EBGP", t5_ok, f"remediate_failed={rem.get('failed')}, restored={restored.get('all_compliant') if restored else False}, states={rstates}")

    # T6: Stop tcpdump and prove encrypted SSHv2 wire traffic (zero cleartext & zero Corp-User leakage)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "scrapli-ssh.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/scrapli-ssh.pcap", str(pcap_path)], check=True)
    _, ssh_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/scrapli-ssh.pcap 'tcp port 22' 2>/dev/null | wc -l")
    _, corp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/scrapli-ssh.pcap 'host 10.84.30.10' 2>/dev/null | wc -l")
    ssh_pkts = int(ssh_pkts_s.strip() or "0")
    corp_pkts = int(corp_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    cleartext_leak = (b"show bgp ipv4" in raw_pcap) or (b"network 10.84.222.0/24" in raw_pcap)
    t6_ok = (len(raw_pcap) > 2000) and (ssh_pkts >= 60) and (corp_pkts == 0) and (not cleartext_leak)
    record("T6_WIRE_PCAP_ENCRYPTED_SSH_ZERO_CLEARTEXT", t6_ok, f"pcap_bytes={len(raw_pcap)}, ssh_pkts={ssh_pkts}, corp_wire_pkts={corp_pkts}, cleartext_leak={cleartext_leak}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
