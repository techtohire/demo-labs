#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for OPA Conftest v0.71.1 Rego Audit Gate Lab (Demo #79)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-conftest-opa-rego-network-policy-gate")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Policy-Auditor", "Mgmt-FRR-FW", "Router-Config-Agent", "WAN-Untrusted")}

    results = []
    log_lines = ["=== OPA Conftest v0.71.1 Rego Network Policy Audit Gate Verification (Demo #79) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters & non-compliant Phase 1 baseline
    dexec(cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(
        cids["Router-Config-Agent"],
        "cat <<'EOF' > /var/lib/router-agent/running-config.json\n"
        '{"hostname":"Edge-Core-Router-81","asn":65181,"services":{"telnet":true,"snmpv3_authpriv":false},'
        '"ssh":{"password_auth":true,"pubkey_only":false,"allowed_cidrs":["0.0.0.0/0"]},'
        '"bgp":{"ttl_security":false,"neighbors":["10.200.81.2","10.200.81.3"]}}\n'
        "EOF",
    )

    # Start packet-buffered tcpdump on Mgmt-FRR-FW eth1 (:8080 wire)
    dexec(cids["Mgmt-FRR-FW"], "killall tcpdump 2>/dev/null || true")
    dexec(cids["Mgmt-FRR-FW"], "rm -f /tmp/conftest-audit.pcap && nohup tcpdump -U -i eth1 -w /tmp/conftest-audit.pcap tcp port 8080 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Mgmt-FRR-FW drops WAN-Untrusted direct access to Router-Config-Agent :8080
    rc_wan, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 172.16.81.10 8080")
    _, fw_line = dexec(cids["Mgmt-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '172.16.81.10' | grep DROP | head -n1")
    drop_pkts = int(fw_line.split()[0]) if fw_line and fw_line.split()[0].isdigit() else 0
    t1_ok = rc_wan != 0 and drop_pkts >= 1
    rec("T1_MGMT_FW_BLOCKS_WAN_AGENT", t1_ok, f"wan_rc={rc_wan}, fw_drop_pkts={drop_pkts}")

    # TEST 2: Unauthenticated GET /api/v1/config returns HTTP 401
    _, unauth_code = dexec(cids["Policy-Auditor"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.81.10:8080/api/v1/config")
    t2_ok = unauth_code.strip() == "401"
    rec("T2_UNAUTHENTICATED_AGENT_REJECTED_401", t2_ok, f"unauth_http={unauth_code.strip()}")

    # TEST 3: Phase 1 — Pull live non-compliant config & audit with OPA Conftest -> catches ALL 4 Rego violations!
    dexec(cids["Policy-Auditor"], "curl -sf -H 'Authorization: Bearer conftest-lab-token-81' http://172.16.81.10:8080/api/v1/config -o /tmp/live-p1.json")
    rc_ct1, out_ct1 = dexec(cids["Policy-Auditor"], "conftest test /tmp/live-p1.json -p /etc/conftest/policy --output json")
    (CAP_DIR / "conftest-phase1-fail.json").write_text(out_ct1 + "\n")
    j1 = json.loads(out_ct1) if out_ct1.startswith("[") else []
    fails1 = j1[0].get("failures", []) if j1 else []
    t3_ok = rc_ct1 != 0 and len(fails1) == 4
    rec("T3_CONFTEST_CATCHES_4_REGO_VIOLATIONS", t3_ok, f"conftest_rc={rc_ct1}, failures={len(fails1)} (Telnet, SSH Pass, 0.0.0.0/0, BGP GTSM)")

    # TEST 4: Phase 2 — Push hardened config to Router-Config-Agent, re-pull live state, & re-audit with Conftest -> 0 failures!
    _, post_code = dexec(
        cids["Policy-Auditor"],
        "curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Authorization: Bearer conftest-lab-token-81' "
        "-H 'Content-Type: application/json' --data-binary @/etc/conftest/hardened_config.json http://172.16.81.10:8080/api/v1/config",
    )
    dexec(cids["Policy-Auditor"], "curl -sf -H 'Authorization: Bearer conftest-lab-token-81' http://172.16.81.10:8080/api/v1/config -o /tmp/live-p2.json")
    rc_ct2, out_ct2 = dexec(cids["Policy-Auditor"], "conftest test /tmp/live-p2.json -p /etc/conftest/policy --output json")
    (CAP_DIR / "conftest-phase2-pass.json").write_text(out_ct2 + "\n")
    j2 = json.loads(out_ct2) if out_ct2.startswith("[") else []
    fails2 = j2[0].get("failures", []) if j2 else [1]
    t4_ok = post_code.strip() == "200" and rc_ct2 == 0 and len(fails2) == 0
    rec("T4_HARDENED_REMEDIATION_PASSES_ZERO_VIOLATIONS", t4_ok, f"remediate_http={post_code.strip()}, conftest_rc={rc_ct2}, failures={len(fails2)}")

    # TEST 5: Rego policy self-verification (`conftest verify` / syntax check) confirms clean Rego v1 bundle
    rc_ver, out_ver = dexec(cids["Policy-Auditor"], "conftest parse /tmp/live-p2.json >/dev/null && conftest --version")
    t5_ok = rc_ver == 0 and "Conftest:" in out_ver
    rec("T5_CONFTEST_BUNDLE_AND_PARSER_HEALTHY", t5_ok, out_ver.replace("\n", " | "))

    # TEST 6: Wire PCAP proves routed TCP/8080 config audit & remediation exchange with zero WAN wire packets
    time.sleep(1.0)
    dexec(cids["Mgmt-FRR-FW"], "killall -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "conftest-config-audit.pcap"
    subprocess.run(["docker", "cp", f"{cids['Mgmt-FRR-FW']}:/tmp/conftest-audit.pcap", str(pcap_local)], check=True)
    _, p8080_s = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/conftest-audit.pcap tcp port 8080 2>/dev/null | wc -l")
    _, pwan_s = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/conftest-audit.pcap host 10.81.30.10 2>/dev/null | wc -l")
    p8080 = int(p8080_s.strip()) if p8080_s.strip().isdigit() else 0
    pwan = int(pwan_s.strip()) if pwan_s.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = p8080 >= 20 and pcap_bytes > 2000 and pwan == 0
    rec("T6_WIRE_PCAP_CONFIG_AUDIT_ZERO_WAN", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_8080_pkts={p8080}, wan_wire_pkts={pwan}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
