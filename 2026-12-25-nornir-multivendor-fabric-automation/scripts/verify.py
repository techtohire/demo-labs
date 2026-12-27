#!/usr/bin/env python3
"""
End-to-end automated verification for the Nornir v3.7.0 Concurrent 3-Vendor Automation lab.
Proves 6 assertions:
  1. Nornir v3.7.0 installed & all temporary OOB-NAT links cleanly DOWN
  2. Concurrent Multi-Vendor Jinja2 Provisioning across Cisco IOSv, Arista cEOS & FRR in parallel threads
  3. Cross-Vendor 3-NOS OSPF Area 0 FULL Adjacency & End-to-End Loopback Reachability (10.180.0.1 <-> 10.180.0.3)
  4. Automated Multi-Vendor Git Configuration Backup committed cleanly across all 3 NOS vendors
  5. Live Dual-Vendor Drift Injection (IOSv rogue static/NTP + cEOS Loopback99), Parallel Nornir Audit & Surgical Remediation
  6. OOB SSH Wire PCAP Evidence captured cleanly on Nornir-Ctrl eth0
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nornir-multivendor-fabric-automation")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=90) as resp:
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


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    ctrl, frr = nodes["Nornir-Ctrl"], nodes["FRR-R3"]

    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    dexec(ctrl, "rm -f /tmp/nornir-multivendor-ssh.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(ctrl, "tcpdump -i eth0 -nn -w /tmp/nornir-multivendor-ssh.pcap 'tcp port 22' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # CHECK 1: Nornir installed & OOB-NAT isolated
    nver = dexec(ctrl, "python3 -c 'import nornir; print(nornir.__version__)'").strip()
    ctrl_oob = dexec(ctrl, "ip link show eth1")
    frr_oob = dexec(frr, "ip link show eth2")
    ok1 = ("3." in nver) and ("DOWN" in ctrl_oob) and ("DOWN" in frr_oob)
    record("1. Nornir Version & OOB-NAT Isolation", ok1, f"Nornir v{nver}; Nornir-Ctrl eth1 & FRR-R3 eth2 DOWN")

    # CHECK 2: Concurrent multi-vendor Jinja2 provisioning
    prov = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py provision"))
    ok2 = (len(prov["failed_hosts"]) == 0) and (len(prov["hosts"]) == 3)
    record("2. Concurrent 3-Vendor Jinja2 Provisioning", ok2, f"provisioned {len(prov['hosts'])} vendors (IOSv/cEOS/FRR) in {prov['elapsed_sec']}s; failed={prov['failed_hosts']}")

    # CHECK 3: Cross-vendor OSPF FULL convergence + Loopback end-to-end ping
    ospf_full = False
    ospf_data = {}
    for _ in range(18):
        ospf_data = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py ospf-check"))
        ios_out = ospf_data["hosts"]["cisco-iosv-r1"]["result"]
        ceos_out = ospf_data["hosts"]["arista-ceos-r2"]["result"]
        frr_out = ospf_data["hosts"]["frr-r3"]["result"]
        if ("FULL" in ios_out) and ("10.180.0.1" in ceos_out) and ("10.180.0.3" in ceos_out) and ("Full" in frr_out or "FULL" in frr_out) and ("10.180.0.1" in frr_out):
            ospf_full = True
            break
        time.sleep(5)
    time.sleep(2.0)
    ping_out = dexec(frr, "ping -c 4 -W 2 -I 10.180.0.3 10.180.0.1", check=False)
    ok3 = ospf_full and ("0% packet loss" in ping_out)
    record("3. 3-Vendor OSPF Area 0 FULL & End-to-End Ping", ok3, "IOSv <-> cEOS <-> FRR all FULL; ping 10.180.0.3 -> 10.180.0.1 0% loss")
    log_lines.extend(["--- OSPF Neighbors (Arista cEOS Core) ---", ospf_data.get("hosts", {}).get("arista-ceos-r2", {}).get("result", "")])

    # CHECK 4: Automated Multi-Vendor Git Backup
    bkp1 = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py backup --commit-msg 'Golden baseline backup (3 vendors)'"))
    ok4 = (len(bkp1["failed_hosts"]) == 0) and ("Golden baseline" in bkp1.get("git_log", ""))
    record("4. Automated 3-Vendor Git Config Backup", ok4, f"committed 3 running-configs in {bkp1['elapsed_sec']}s")

    # CHECK 5: Live Drift Injection -> Parallel Nornir Audit -> Surgical Remediation -> Re-Audit
    dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py inject-drift")
    bkp2 = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py backup --commit-msg 'Captured rogue drift on IOSv & cEOS'"))
    audit_bad = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py audit"))
    ios_f = audit_bad["hosts"]["cisco-iosv-r1"]["result"]["findings"]
    ceos_f = audit_bad["hosts"]["arista-ceos-r2"]["result"]["findings"]
    frr_f = audit_bad["hosts"]["frr-r3"]["result"]["findings"]
    git_diff = dexec(ctrl, "cd /opt/nornir-lab/git-backups && git diff HEAD~1 HEAD --stat && git diff HEAD~1 HEAD | grep -E '^[+-](ip route|ntp server|interface Loopback99|   description ROGUE)' || true")

    rem = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py remediate"))
    audit_good = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py audit"))
    bkp3 = json.loads(dexec(ctrl, "python3 /opt/nornir-lab/nornir_runner.py backup --commit-msg 'Post-remediation clean golden state'"))
    all_clean = all(v["result"]["compliant"] for v in audit_good["hosts"].values())
    ok5 = (len(ios_f) > 0) and (len(ceos_f) > 0) and (len(frr_f) == 0) and all_clean
    record("5. Dual-Vendor Drift Detection & Auto-Remediation", ok5, f"detected IOSv={ios_f}, cEOS={ceos_f}; remediated in {rem['elapsed_sec']}s -> 3/3 compliant")
    (CAPTURES / "nornir-audit-drift.json").write_text(json.dumps({"pre_remediation": audit_bad, "post_remediation": audit_good, "git_log": bkp3.get("git_log", "")}, indent=2) + "\n")
    log_lines.extend(["--- Git Drift Diff ---", git_diff.strip()])

    # CHECK 6: Wire PCAP Evidence
    dexec(ctrl, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "nornir-multivendor-ssh.pcap"
    subprocess.run(["docker", "cp", f"{ctrl['properties']['container_id']}:/tmp/nornir-multivendor-ssh.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = pcap_size > 10000
    record("6. OOB SSH Wire PCAP Evidence", ok6, f"captured {pcap_size} bytes across parallel 3-vendor SSH sessions")

    log_lines.append(f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
