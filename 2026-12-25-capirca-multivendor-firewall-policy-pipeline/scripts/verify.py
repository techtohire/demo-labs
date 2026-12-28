#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Google Capirca Multi-Vendor Policy Pipeline Lab (Demo #78)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-capirca-multivendor-firewall-policy-pipeline")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Policy-Compiler", "Edge-FRR-FW", "DMZ-Services", "WAN-Untrusted")}

    results = []
    log_lines = ["=== Google Capirca Multi-Vendor Declarative Firewall Policy Pipeline Verification (Demo #78) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Start packet-buffered tcpdump on Edge-FRR-FW eth0 (SSHv2 :22 + DMZ traffic)
    dexec(cids["Edge-FRR-FW"], "killall tcpdump 2>/dev/null || true")
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/capirca-deploy.pcap && nohup tcpdump -U -i eth0 -w /tmp/capirca-deploy.pcap 'tcp port 22 or tcp port 443 or tcp port 8443' >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1 & 2: Compile Phase 1 to BOTH Cisco IOS extended ACL & Linux iptables + deploy over pinned Ed25519 SSHv2
    rc_p1, out_p1 = dexec(cids["Policy-Compiler"], "python3 /usr/local/bin/compile_and_deploy.py /etc/capirca/pol/edge_dmz_phase1.pol /tmp/capirca-out --deploy")
    j1 = json.loads(out_p1) if rc_p1 == 0 and out_p1.startswith("{") else {}
    if rc_p1 == 0:
        subprocess.run(["docker", "cp", f"{cids['Policy-Compiler']}:/tmp/capirca-out/edge_dmz_phase1.acl", str(CAP_DIR / "edge_dmz_phase1.acl")], check=True)
        subprocess.run(["docker", "cp", f"{cids['Policy-Compiler']}:/tmp/capirca-out/edge_dmz_phase1.ipt", str(CAP_DIR / "edge_dmz_phase1.ipt")], check=True)
    acl_txt = (CAP_DIR / "edge_dmz_phase1.acl").read_text() if (CAP_DIR / "edge_dmz_phase1.acl").exists() else ""
    t1_ok = rc_p1 == 0 and "ip access-list extended edge-dmz-acl" in acl_txt and j1.get("iptables_rule_lines", 0) >= 4
    rec("T1_CAPIRCA_MULTIVENDOR_IOS_AND_IPTABLES_COMPILE", t1_ok, f"ios_lines={j1.get('cisco_acl_lines')}, ipt_rules={j1.get('iptables_rule_lines')}")

    t2_ok = rc_p1 == 0 and j1.get("deployed") is True and j1.get("fw_rules_active", 0) >= 5
    rec("T2_PHASE1_DEPLOYED_OVER_PINNED_SSH", t2_ok, f"deployed={j1.get('deployed')}, fw_active_lines={j1.get('fw_rules_active')}")

    # TEST 3: Live Phase 1 enforcement — Corp :443 allowed; Corp :8443 & :5432 blocked; WAN :443 & :5432 blocked!
    rc_c443, out_c443 = dexec(cids["Policy-Compiler"], "curl -sf --max-time 3 http://172.16.80.10:443/")
    rc_c8443, _ = dexec(cids["Policy-Compiler"], "nc -z -w 2 172.16.80.10 8443")
    rc_c5432, _ = dexec(cids["Policy-Compiler"], "nc -z -w 2 172.16.80.10 5432")
    rc_w443, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 172.16.80.10 443")
    rc_w5432, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 172.16.80.10 5432")
    t3_ok = rc_c443 == 0 and "https-api" in out_c443 and rc_c8443 != 0 and rc_c5432 != 0 and rc_w443 != 0 and rc_w5432 != 0
    rec("T3_PHASE1_LIVE_FIREWALL_ENFORCEMENT", t3_ok, f"corp_443={rc_c443}, corp_8443={rc_c8443}, corp_5432={rc_c5432}, wan_443={rc_w443}, wan_5432={rc_w5432}")

    # TEST 4: Phase 2 declarative Policy-as-Code update (adds allow-corp-telemetry :8443) -> recompile & redeploy!
    rc_p2, out_p2 = dexec(cids["Policy-Compiler"], "python3 /usr/local/bin/compile_and_deploy.py /etc/capirca/pol/edge_dmz_phase2.pol /tmp/capirca-out --deploy")
    if rc_p2 == 0:
        subprocess.run(["docker", "cp", f"{cids['Policy-Compiler']}:/tmp/capirca-out/edge_dmz_phase2.acl", str(CAP_DIR / "edge_dmz_phase2.acl")], check=True)
        subprocess.run(["docker", "cp", f"{cids['Policy-Compiler']}:/tmp/capirca-out/edge_dmz_phase2.ipt", str(CAP_DIR / "edge_dmz_phase2.ipt")], check=True)
    rc_c8443_p2, out_c8443_p2 = dexec(cids["Policy-Compiler"], "curl -sf --max-time 3 http://172.16.80.10:8443/")
    rc_c5432_p2, _ = dexec(cids["Policy-Compiler"], "nc -z -w 2 172.16.80.10 5432")
    rc_w8443_p2, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 172.16.80.10 8443")
    t4_ok = rc_p2 == 0 and rc_c8443_p2 == 0 and "telemetry-api" in out_c8443_p2 and rc_c5432_p2 != 0 and rc_w8443_p2 != 0
    rec("T4_PHASE2_DECLARATIVE_8443_OPENED_DB_STILL_BLOCKED", t4_ok, f"corp_8443_p2={rc_c8443_p2}, corp_5432_p2={rc_c5432_p2}, wan_8443_p2={rc_w8443_p2}")

    # TEST 5: Strict Paramiko RejectPolicy blocks unpinned SSH host key & WAN cannot reach Edge-FRR-FW :22
    rc_unp, _ = dexec(
        cids["Policy-Compiler"],
        "python3 -c \"import paramiko; c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.RejectPolicy()); c.connect('10.80.10.1', username='root', key_filename='/root/.ssh/id_ed25519', allow_agent=False, look_for_keys=False)\"",
    )
    rc_w22, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 10.80.30.1 22")
    t5_ok = rc_unp != 0 and rc_w22 != 0
    rec("T5_REJECTPOLICY_AND_WAN_SSH_BLOCKED", t5_ok, f"unpinned_ssh_rc={rc_unp}, wan_ssh_rc={rc_w22}")

    # TEST 6: Wire PCAP proves encrypted SSHv2 policy push + live permitted :443/:8443 flows
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "killall -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "capirca-policy-deploy.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/capirca-deploy.pcap", str(pcap_local)], check=True)
    _, p22_s = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/capirca-deploy.pcap tcp port 22 2>/dev/null | wc -l")
    _, pdmz_s = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/capirca-deploy.pcap 'tcp port 443 or tcp port 8443' 2>/dev/null | wc -l")
    p22 = int(p22_s.strip()) if p22_s.strip().isdigit() else 0
    pdmz = int(pdmz_s.strip()) if pdmz_s.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    cleartext_ssh_leak = b"iptables-nft -P FORWARD DROP" in pcap_local.read_bytes()
    t6_ok = p22 >= 40 and pdmz >= 10 and pcap_bytes > 10000 and not cleartext_ssh_leak
    rec("T6_WIRE_PCAP_ENCRYPTED_SSH_AND_DMZ_FLOWS", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_22_pkts={p22}, dmz_pkts={pdmz}, ssh_cleartext_leak={cleartext_ssh_leak}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
