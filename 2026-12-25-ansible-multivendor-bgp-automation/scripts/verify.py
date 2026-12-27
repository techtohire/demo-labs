#!/usr/bin/env python3
"""
End-to-End Automated Verification Suite for Demo #10:
Ansible Multi-Vendor 3-AS eBGP Automation & Idempotent Drift Remediation Lab.

Proves 6 live Ansible & multi-vendor BGP checks:
  Check 1: Live `ansible-playbook provision.yml` configures Arista DC-CEOS1 (AS 65100),
           FRR WAN-FRR1 (AS 65200), and FRR Branch-FRR2 (AS 65300) over OOB SSH
  Check 2: True Ansible Idempotency — re-running `provision.yml` yields `changed=0` across all 3 routers!
  Check 3: Live `ansible-playbook audit_verify.yml` proves 3-AS eBGP convergence
           (AS Path `65200 65300` on Arista, `65200 65100` on FRR)
  Check 4: Zero-loss end-to-end DC-Tenant (10.100.1.1) <-> Branch-LAN (10.200.1.1) ping across 3 ASNs!
  Check 5: Live Drift Injection + `ansible-playbook --check --diff` Dry-Run Catch +
           Automated Remediation (`changed>0` heals drift -> follow-up run proves `changed=0`!)
  Check 6: Live cross-vendor eBGP PCAP captured on WAN-FRR1 eth1 (`captures/ansible-ebgp-3as.pcap`)!

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ansible-multivendor-bgp-automation")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"
CAPTURES.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    url = f"{GNS3_SERVER}/v2{path}"
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def get_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True)
    return p.returncode, p.stdout.decode(errors="ignore"), p.stderr.decode(errors="ignore")


def main():
    pid, nodes = get_nodes()
    ctrl = nodes["Ansible-Ctrl"]
    wan = nodes["WAN-FRR1"]
    br = nodes["Branch-FRR2"]

    lines, results = [], []

    def log(msg: str):
        print(msg)
        lines.append(msg)

    def record(name: str, ok: bool, detail: str):
        log(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok))

    log("=== Ansible Multi-Vendor 3-AS eBGP Automation & Drift Verification ===")

    # Start live cross-vendor eBGP capture on WAN-FRR1 eth1 (facing Arista DC-CEOS1)
    dexec(wan, "rm -f /tmp/ansible-ebgp-3as.pcap; nohup tcpdump -i eth1 -w /tmp/ansible-ebgp-3as.pcap -c 160 >/dev/null 2>&1 &")
    time.sleep(1)

    # Check 1: First Ansible provision run
    log("\n--- Check 1: Live ansible-playbook provision.yml (Arista cEOS + 2x FRR) ---")
    rc1, out1, err1 = dexec(ctrl, "ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i /opt/ansible-lab/inventory.ini /opt/ansible-lab/provision.yml")
    log(out1.strip())
    if err1.strip():
        log(err1.strip())
    prov_ok = (rc1 == 0 and "failed=0" in out1 and "unreachable=0" in out1)
    record("Check 1 (Ansible Multi-Vendor 3-AS eBGP Provisioning)", prov_ok, f"rc={rc1}")

    # Check 2: Idempotency check (second run must report changed=0 on all 3 routers!)
    log("\n--- Check 2: True Ansible Idempotency Verification (Second Run -> changed=0) ---")
    rc2, out2, _ = dexec(ctrl, "ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i /opt/ansible-lab/inventory.ini /opt/ansible-lab/provision.yml")
    recap2 = "\n".join(ln for ln in out2.splitlines() if "changed=" in ln or "PLAY RECAP" in ln)
    log(recap2)
    idem_ok = (
        rc2 == 0
        and out2.count("changed=0") >= 3
        and "failed=0" in out2
    )
    record("Check 2 (Idempotent Re-Run changed=0 Across All 3 Routers)", idem_ok, f"changed_zero_hosts={out2.count('changed=0')}")

    # Wait for 3-AS eBGP convergence
    log("\n--- Checks 3 & 4: Waiting 15s for 3-AS eBGP (65100 <-> 65200 <-> 65300) & Running audit_verify.yml ---")
    time.sleep(15)
    rc3, out3, err3 = dexec(ctrl, "ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i /opt/ansible-lab/inventory.ini /opt/ansible-lab/audit_verify.yml")
    log(out3.strip())
    if err3.strip():
        log(err3.strip())
    audit_ok = (rc3 == 0 and "failed=0" in out3 and "unreachable=0" in out3)
    record("Check 3 (3-AS Multi-Vendor eBGP Convergence & AS-Path Verification)", audit_ok, f"rc={rc3}")
    record("Check 4 (DC-Tenant 10.100.1.1 <-> Branch-LAN 10.200.1.1 0% Loss Ping)", audit_ok, "verified bidirectionally in audit_verify.yml")

    # Check 5: Live Drift Injection + `--check --diff` Dry-Run Catch + Automated Healing
    log("\n--- Check 5: Live Drift Injection + Ansible --check --diff + Auto-Remediation ---")
    dexec(br, "echo 'UNAUTHORIZED-MANUAL-EDIT' > /etc/motd && sed -i 's/description WAN-FRR1/description ROGUE-MANUAL-DRIFT/' /etc/frr/frr.conf")
    rc_chk, out_chk, _ = dexec(ctrl, "ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i /opt/ansible-lab/inventory.ini /opt/ansible-lab/provision.yml --check --diff --limit Branch-FRR2")
    (CAPTURES / "ansible-drift-diff.txt").write_text(out_chk)
    drift_caught = (rc_chk == 0 and "ROGUE-MANUAL-DRIFT" in out_chk and "changed=" in out_chk and "changed=0" not in out_chk.split("PLAY RECAP")[-1])
    log("--- Dry-Run --check --diff Output (excerpt) ---")
    log("\n".join(ln for ln in out_chk.splitlines() if ln.startswith(("-", "+", "changed:", "Branch-FRR2")) or "PLAY RECAP" in ln))

    rc_heal, out_heal, _ = dexec(ctrl, "ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i /opt/ansible-lab/inventory.ini /opt/ansible-lab/provision.yml --limit Branch-FRR2")
    rc_post, out_post, _ = dexec(ctrl, "ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i /opt/ansible-lab/inventory.ini /opt/ansible-lab/provision.yml --limit Branch-FRR2")
    healed_ok = (rc_heal == 0 and rc_post == 0 and "changed=0" in out_post.split("PLAY RECAP")[-1])
    log(f"Post-remediation idempotent recap: {out_post.split('PLAY RECAP')[-1].strip()}")
    record("Check 5 (Drift --check --diff Catch & Automated Remediation to changed=0)", drift_caught and healed_ok, f"drift_caught={drift_caught}, healed_idempotent={healed_ok}")

    # Check 6: Capture live cross-vendor eBGP PCAP
    dexec(wan, "killall tcpdump 2>/dev/null || true")
    time.sleep(1)
    cid = wan["properties"]["container_id"]
    subprocess.run(["docker", "cp", f"{cid}:/tmp/ansible-ebgp-3as.pcap", str(CAPTURES / "ansible-ebgp-3as.pcap")], check=False)
    pcap_size = (CAPTURES / "ansible-ebgp-3as.pcap").stat().st_size if (CAPTURES / "ansible-ebgp-3as.pcap").exists() else 0
    log(f"\n--- Check 6: Live Cross-Vendor eBGP PCAP (WAN-FRR1 eth1 <-> Arista DC-CEOS1) ---")
    log(f"PCAP archived: captures/ansible-ebgp-3as.pcap ({pcap_size:,} bytes)")
    record("Check 6 (Cross-Vendor eBGP Wire PCAP Captured)", pcap_size > 500, f"pcap_bytes={pcap_size}")

    passed = sum(1 for _, ok in results if ok)
    log(f"\nSUMMARY: {passed}/{len(results)} CHECKS PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
