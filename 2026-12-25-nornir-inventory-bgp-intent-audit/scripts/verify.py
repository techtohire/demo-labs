#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Nornir 3.7.0 Inventory-Driven Spine/Leaf Intent Lab (Demo #70)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nornir-inventory-bgp-intent-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Nornir-Controller", "Mgmt-FRR-FW", "Spine-FRR-1", "Leaf-FRR-1", "Corp-User")}

    results = []
    log_lines = ["=== Nornir 3.7.0 Inventory-Driven Spine/Leaf Intent Audit & Remediation Verification (Demo #70) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters
    dexec(cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")

    # Start packet-buffered tcpdump on Mgmt-FRR-FW eth1 (Core Spine/Leaf SSHv2 wire)
    dexec(cids["Mgmt-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/nornir-fleet.pcap")
    dexec(cids["Mgmt-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/nornir-fleet.pcap tcp port 22 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Mgmt-FRR-FW drops Corp-User SSH (:22) to BOTH Spine-FRR-1 & Leaf-FRR-1
    rc_u1, _ = dexec(cids["Corp-User"], "nc -z -w 2 172.16.71.11 22")
    rc_u2, _ = dexec(cids["Corp-User"], "nc -z -w 2 172.16.71.12 22")
    _, fw_cnt = dexec(cids["Mgmt-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '172.16.71.0/24' | grep DROP | head -n1")
    drop_pkts = int(fw_cnt.split()[0]) if fw_cnt and fw_cnt.split()[0].isdigit() else 0
    t1_ok = rc_u1 != 0 and rc_u2 != 0 and drop_pkts >= 2
    rec("T1_MGMT_FW_BLOCKS_CORP_SSH_TO_FLEET", t1_ok, f"spine_rc={rc_u1}, leaf_rc={rc_u2}, fw_drop_pkts={drop_pkts}")

    # TEST 2: Nornir F-filter targets ONLY Spine-FRR-1, and full fleet audit proves 2/2 COMPLIANT
    rc_sp, out_sp = dexec(cids["Nornir-Controller"], "python3 /usr/local/bin/nornir_intent.py audit spine")
    rc_all, out_all = dexec(cids["Nornir-Controller"], "python3 /usr/local/bin/nornir_intent.py audit all")
    sp_data = json.loads(out_sp) if rc_sp == 0 else {}
    all_data = json.loads(out_all) if rc_all == 0 else {}
    t2_ok = (
        list(sp_data.keys()) == ["Spine-FRR-1"]
        and len(all_data) == 2
        and all(v["compliant"] for v in all_data.values())
    )
    rec("T2_NORNIR_FILTER_AND_BASELINE_COMPLIANT", t2_ok, f"spine_filter_hosts={list(sp_data.keys())}, fleet_compliant={sum(v['compliant'] for v in all_data.values())}/2")

    # TEST 3: Inject multi-role drift (forbidden route on Spine + missing intent loopback on Leaf) -> 2/2 caught!
    dexec(cids["Spine-FRR-1"], "vtysh -c 'conf t' -c 'ip route 198.51.100.0/24 blackhole' -c 'end'")
    dexec(cids["Leaf-FRR-1"], "vtysh -c 'conf t' -c 'interface lo' -c 'no ip address 10.255.71.2/32' -c 'end'")
    rc_dr, out_dr = dexec(cids["Nornir-Controller"], "python3 /usr/local/bin/nornir_intent.py audit all")
    dr_data = json.loads(out_dr) if rc_dr == 0 else {}
    sp_issues = dr_data.get("Spine-FRR-1", {}).get("issues", [])
    lf_issues = dr_data.get("Leaf-FRR-1", {}).get("issues", [])
    t3_ok = (
        rc_dr == 0
        and any("forbidden_route:198.51.100.0/24" in x for x in sp_issues)
        and any("missing_loopback:10.255.71.2/32" in x for x in lf_issues)
    )
    rec("T3_NORNIR_MULTI_ROLE_DRIFT_DETECTED", t3_ok, f"spine_issues={sp_issues}, leaf_issues={lf_issues}")

    # TEST 4: Nornir threaded remediation reconciles BOTH routers concurrently -> 2/2 COMPLIANT!
    rc_rem, _ = dexec(cids["Nornir-Controller"], "python3 /usr/local/bin/nornir_intent.py remediate all")
    rc_re, out_re = dexec(cids["Nornir-Controller"], "python3 /usr/local/bin/nornir_intent.py audit all")
    re_data = json.loads(out_re) if rc_re == 0 else {}
    (CAP_DIR / "nornir-compliance-report.json").write_text(out_re + "\n")
    t4_ok = rc_rem == 0 and rc_re == 0 and len(re_data) == 2 and all(v["compliant"] for v in re_data.values())
    rec("T4_NORNIR_CONCURRENT_INTENT_REMEDIATED", t4_ok, f"remediate_rc={rc_rem}, post_compliant={sum(v['compliant'] for v in re_data.values())}/2")

    # TEST 5: Nornir golden config archive with 2/2 exact SHA-256 verification
    rc_ar, out_ar = dexec(cids["Nornir-Controller"], "python3 /usr/local/bin/nornir_intent.py archive all")
    ar_data = json.loads(out_ar) if rc_ar == 0 else {}
    for host_key in ("Spine-FRR-1", "Leaf-FRR-1"):
        fn = f"{host_key.lower()}.conf"
        subprocess.run(["docker", "cp", f"{cids['Nornir-Controller']}:/tmp/nornir-backups/{fn}", str(CAP_DIR / fn)], check=True)
    t5_ok = rc_ar == 0 and len(ar_data) == 2 and all(v["sha_match"] and v["bytes"] > 100 for v in ar_data.values())
    rec(
        "T5_NORNIR_GOLDEN_ARCHIVE_SHA256",
        t5_ok,
        f"spine_sha={ar_data.get('Spine-FRR-1',{}).get('sha256')}({ar_data.get('Spine-FRR-1',{}).get('sha_match')}), "
        f"leaf_sha={ar_data.get('Leaf-FRR-1',{}).get('sha256')}({ar_data.get('Leaf-FRR-1',{}).get('sha_match')})",
    )

    # TEST 6: Flush & inspect live encrypted TCP/22 PCAP to BOTH Spine-FRR-1 & Leaf-FRR-1
    time.sleep(1.0)
    dexec(cids["Mgmt-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "nornir-fleet.pcap"
    subprocess.run(["docker", "cp", f"{cids['Mgmt-FRR-FW']}:/tmp/nornir-fleet.pcap", str(pcap_local)], check=True)
    _, sp_pkts_s = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/nornir-fleet.pcap host 172.16.71.11 2>/dev/null | wc -l")
    _, lf_pkts_s = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/nornir-fleet.pcap host 172.16.71.12 2>/dev/null | wc -l")
    sp_pkts = int(sp_pkts_s.strip()) if sp_pkts_s.strip().isdigit() else 0
    lf_pkts = int(lf_pkts_s.strip()) if lf_pkts_s.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    cleartext_leak = b"10.255.71.1" in pcap_local.read_bytes() or b"router bgp 65101" in pcap_local.read_bytes()
    t6_ok = sp_pkts >= 60 and lf_pkts >= 60 and not cleartext_leak
    rec("T6_WIRE_PCAP_ENCRYPTED_SPINE_LEAF", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, spine_pkts={sp_pkts}, leaf_pkts={lf_pkts}, cleartext_leak={cleartext_leak}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
