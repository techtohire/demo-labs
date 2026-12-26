#!/usr/bin/env python3
"""
End-to-end automated verification for the PyInfra Multi-Router 3-AS eBGP Automation lab.
Proves 6 assertions:
  1. PyInfra runtime, passwordless SSH & OOB-NAT isolation (all eth1/eth3 NAT links DOWN)
  2. Parallel PyInfra 3-AS eBGP provisioning (AS 65401 <-> AS 65402 <-> AS 65403)
  3. Zero-Change Idempotency (second PyInfra run performs 0 template changes across all 3 routers)
  4. 3-AS eBGP Convergence, exact AS Paths (65402 65403 / 65402 65401) & 0% loss end-to-end pings
  5. Live --dry --diff Drift Detection on tampered AS65402-Core (only .99.12 shows diff!)
  6. Automated PyInfra Self-Healing, clean re-convergence & live SSH/BGP PCAP capture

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
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-pyinfra-multirouter-ebgp-automation")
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
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, capture_output=True)
    out = p.stdout.decode(errors="ignore") + p.stderr.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}")
    return out


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    ctrl = nodes["PyInfra-Ctrl"]
    r1, r2, r3 = nodes["AS65401-Edge"], nodes["AS65402-Core"], nodes["AS65403-Branch"]
    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    # Start PCAP on PyInfra-Ctrl eth0 to capture parallel SSH automation traffic
    dexec(ctrl, "rm -f /tmp/pyinfra-ebgp-automation.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(ctrl, "tcpdump -i eth0 -nn -w /tmp/pyinfra-ebgp-automation.pcap 'tcp port 22' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # TEST 1: PyInfra runtime, SSH reachability & OOB-NAT isolation
    pyver = dexec(ctrl, "/opt/pyinfra-venv/bin/pyinfra --version").strip()
    ctrl_eth1 = dexec(ctrl, "ip link show eth1")
    r_eth3 = [dexec(r, "ip link show eth3") for r in (r1, r2, r3)]
    ok1 = ("pyinfra" in pyver.lower()) and ("DOWN" in ctrl_eth1) and all("DOWN" in x for x in r_eth3)
    record("1. PyInfra Runtime & OOB-NAT Isolation", ok1, f"{pyver}; all OOB-NAT links DOWN")

    # TEST 2: Initial Parallel PyInfra 3-AS eBGP Provisioning
    t0 = time.time()
    run1 = dexec(ctrl, "cd /opt/pyinfra-lab && /opt/pyinfra-venv/bin/pyinfra -y --ssh-user root --ssh-key /root/.ssh/id_ed25519 inventory.py deploy_ebgp.py")
    dt1 = time.time() - t0
    ok2 = ("Render authoritative FRR eBGP config" in run1) and ("[10.140.99.11] Success" in run1) and ("[10.140.99.12] Success" in run1) and ("[10.140.99.13] Success" in run1)
    record("2. Parallel PyInfra 3-AS eBGP Provisioning", ok2, f"provisioned AS 65401, 65402 & 65403 in {dt1:.1f}s")
    log_lines.extend(["--- PyInfra Run #1 (Initial Provision) ---", run1.strip()])
    (CAPTURES / "pyinfra-run1.txt").write_text(run1)

    # TEST 3: Zero-Change Idempotency (Run #2 must NOT touch /etc/frr/frr.conf on any router)
    run2 = dexec(ctrl, "cd /opt/pyinfra-lab && /opt/pyinfra-venv/bin/pyinfra -y --ssh-user root --ssh-key /root/.ssh/id_ed25519 inventory.py deploy_ebgp.py")
    no_change_count = run2.count("No changes")
    ok3 = (no_change_count >= 3) and ("Apply updated FRR eBGP configuration cleanly" not in run2)
    record("3. Zero-Change Idempotency Verification", ok3, f"3/3 routers reported No changes on frr.conf (count={no_change_count}); 0 FRR reloads triggered")
    log_lines.extend(["--- PyInfra Run #2 (Idempotency Check) ---", run2.strip()])

    # TEST 4: 3-AS eBGP Convergence, AS Paths & End-to-End Routed Pings
    for _ in range(25):
        bgp1 = dexec(r1, "vtysh -c 'show ip bgp'")
        bgp3 = dexec(r3, "vtysh -c 'show ip bgp'")
        if ("172.16.143.0/24" in bgp1) and ("172.16.141.0/24" in bgp3):
            break
        time.sleep(2)
    bgp1_sum = dexec(r1, "vtysh -c 'show bgp summary'")
    bgp2_sum = dexec(r2, "vtysh -c 'show bgp summary'")
    bgp3_sum = dexec(r3, "vtysh -c 'show bgp summary'")
    ping_1_3 = dexec(r1, "ping -c 3 -I 172.16.141.1 172.16.143.1", check=False)
    ping_3_1 = dexec(r3, "ping -c 3 -I 172.16.143.1 172.16.141.1", check=False)
    ok4 = (
        ("65402 65403" in bgp1)
        and ("65402 65401" in bgp3)
        and ("0% packet loss" in ping_1_3)
        and ("0% packet loss" in ping_3_1)
    )
    record("4. 3-AS eBGP Convergence & End-to-End Reachability", ok4, "AS paths 65402 65403 & 65402 65401 verified; 0% ICMP loss 172.16.141.1 <-> 172.16.143.1")
    log_lines.extend([
        "--- AS65401-Edge BGP Table ---", bgp1.strip(),
        "--- AS65402-Core BGP Summary ---", bgp2_sum.strip(),
        "--- AS65403-Branch BGP Table ---", bgp3.strip(),
    ])

    # TEST 5: Live --dry --diff Drift Detection on Tampered AS65402-Core
    dexec(r2, "printf '! ROGUE_MANUAL_DRIFT\\nip prefix-list ROGUE-LEAK seq 99 permit 192.0.2.0/24\\n' >> /etc/frr/frr.conf")
    dry_diff = dexec(ctrl, "cd /opt/pyinfra-lab && /opt/pyinfra-venv/bin/pyinfra --dry --diff --ssh-user root --ssh-key /root/.ssh/id_ed25519 inventory.py deploy_ebgp.py")
    ok5 = (
        ("ROGUE-LEAK" in dry_diff)
        and ("[10.140.99.12] Will modify /etc/frr/frr.conf" in dry_diff)
        and ("[10.140.99.11] Will modify /etc/frr/frr.conf" not in dry_diff)
        and ("[10.140.99.13] Will modify /etc/frr/frr.conf" not in dry_diff)
    )
    record("5. Live --dry --diff Drift Detection", ok5, "caught ROGUE-LEAK tamper strictly on AS65402-Core (10.140.99.12); AS65401 & AS65403 clean")
    log_lines.extend(["--- PyInfra --dry --diff Drift Audit ---", dry_diff.strip()])
    (CAPTURES / "pyinfra-dry-diff.txt").write_text(dry_diff)

    # TEST 6: Automated PyInfra Self-Healing + Post-Heal Idempotency + PCAP Evidence
    heal_out = dexec(ctrl, "cd /opt/pyinfra-lab && /opt/pyinfra-venv/bin/pyinfra -y --ssh-user root --ssh-key /root/.ssh/id_ed25519 inventory.py deploy_ebgp.py")
    rogue_left = dexec(r2, "grep -c ROGUE-LEAK /etc/frr/frr.conf || true", check=False).strip()
    post_check = dexec(ctrl, "cd /opt/pyinfra-lab && /opt/pyinfra-venv/bin/pyinfra -y --ssh-user root --ssh-key /root/.ssh/id_ed25519 inventory.py deploy_ebgp.py")
    ping_post = dexec(r1, "ping -c 2 -I 172.16.141.1 172.16.143.1", check=False)

    dexec(ctrl, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "pyinfra-ebgp-automation.pcap"
    subprocess.run(["docker", "cp", f"{ctrl['properties']['container_id']}:/tmp/pyinfra-ebgp-automation.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0

    ok6 = (
        rogue_left == "0"
        and post_check.count("No changes") >= 3
        and "Apply updated FRR eBGP configuration cleanly" not in post_check
        and "0% packet loss" in ping_post
        and pcap_size > 2000
    )
    record(
        "6. Automated Drift Healing, Re-Convergence & PCAP",
        ok6,
        f"ROGUE-LEAK removed (count={rogue_left}), post-heal 3/3 No changes, 0% ICMP loss, PCAP={pcap_size} bytes",
    )
    log_lines.extend(["--- PyInfra Self-Heal Output ---", heal_out.strip(), f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED"])
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    print(f"\nSaved verification output to {CAPTURES / 'verify-output.txt'}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
