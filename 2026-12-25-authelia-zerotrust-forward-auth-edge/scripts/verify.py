#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Authelia v4.39.28 Zero-Trust Forward-Auth Edge Lab (Demo #77)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-authelia-zerotrust-forward-auth-edge")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Client", "Edge-FRR-FW", "Auth-Edge-Gateway", "Internal-App", "WAN-Untrusted")}

    results = []
    log_lines = ["=== Authelia v4.39.28 Zero-Trust Forward-Auth Edge Verification (Demo #77) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters & client cookie jars
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Corp-Client"], "rm -f /tmp/alice.jar /tmp/admin.jar")

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (HTTPS :443 wire)
    dexec(cids["Edge-FRR-FW"], "killall tcpdump 2>/dev/null || true")
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/authelia-edge.pcap && nohup tcpdump -U -i eth1 -w /tmp/authelia-edge.pcap tcp port 443 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW drops direct Internal-App :8080 & direct Authelia :9091 bypasses from BOTH WAN & Corp
    rc_w8080, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 10.79.20.10 8080")
    rc_c8080, _ = dexec(cids["Corp-Client"], "nc -z -w 2 10.79.20.10 8080")
    rc_w9091, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 172.16.79.10 9091")
    rc_c9091, _ = dexec(cids["Corp-Client"], "nc -z -w 2 172.16.79.10 9091")
    _, fw_drops = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep DROP")
    drop_total = sum(int(ln.split()[0]) for ln in fw_drops.splitlines() if ln.split() and ln.split()[0].isdigit())
    t1_ok = rc_w8080 != 0 and rc_c8080 != 0 and rc_w9091 != 0 and rc_c9091 != 0 and drop_total >= 4
    rec("T1_FW_BLOCKS_DIRECT_APP_AND_AUTHELIA_BYPASS", t1_ok, f"wan_8080={rc_w8080}, corp_8080={rc_c8080}, wan_9091={rc_w9091}, corp_9091={rc_c9091}, fw_drop_pkts={drop_total}")

    # TEST 2: Unauthenticated WAN & Corp requests to app.lab.internal & admin.lab.internal rejected HTTP 401
    _, wan_code = dexec(cids["WAN-Untrusted"], "curl -s -o /dev/null -w '%{http_code}' --cacert /etc/lab-edge-ca.crt https://app.lab.internal/api/status")
    _, corp_code = dexec(cids["Corp-Client"], "curl -s -o /dev/null -w '%{http_code}' --cacert /etc/lab-edge-ca.crt https://admin.lab.internal/api/config")
    t2_ok = wan_code.strip() == "401" and corp_code.strip() == "401"
    rec("T2_UNAUTHENTICATED_REQUESTS_BLOCKED_401", t2_ok, f"wan_app_http={wan_code.strip()}, corp_admin_http={corp_code.strip()}")

    # TEST 3: Standard user alice logs in via /api/firstfactor -> allowed HTTP 200 on app.lab.internal with Remote-User/Groups
    _, login_alice = dexec(
        cids["Corp-Client"],
        "curl -s -w '\\n%{http_code}' --cacert /etc/lab-edge-ca.crt -c /tmp/alice.jar "
        "-H 'Content-Type: application/json' "
        "-d '{\"username\":\"alice\",\"password\":\"Lab79UserPass!\",\"keepMeLoggedIn\":false}' "
        "https://auth.lab.internal/api/firstfactor",
    )
    alice_login_code = login_alice.splitlines()[-1].strip() if login_alice else ""
    rc_a_app, out_a_app = dexec(cids["Corp-Client"], "curl -sf --cacert /etc/lab-edge-ca.crt -b /tmp/alice.jar https://app.lab.internal/api/orders")
    (CAP_DIR / "authelia-alice-app-200.json").write_text(out_a_app + "\n")
    ja = json.loads(out_a_app) if rc_a_app == 0 and out_a_app.startswith("{") else {}
    t3_ok = (
        alice_login_code == "200"
        and rc_a_app == 0
        and ja.get("remote_user") == "alice"
        and "corp-users" in ja.get("remote_groups", "")
    )
    rec("T3_ALICE_SSO_LOGIN_AND_APP_200_HEADERS", t3_ok, f"login_http={alice_login_code}, remote_user={ja.get('remote_user')}, groups={ja.get('remote_groups')}")

    # TEST 4: RBAC Least Privilege — authenticated user alice is DENIED HTTP 403 on admin.lab.internal!
    _, alice_admin_code = dexec(cids["Corp-Client"], "curl -s -o /dev/null -w '%{http_code}' --cacert /etc/lab-edge-ca.crt -b /tmp/alice.jar https://admin.lab.internal/api/config")
    t4_ok = alice_admin_code.strip() == "403"
    rec("T4_RBAC_DENIES_ALICE_ON_ADMIN_403", t4_ok, f"alice_admin_http={alice_admin_code.strip()} (expected 403 Forbidden)")

    # TEST 5: Admin user netadmin (group:netsec-admins) logs in -> allowed HTTP 200 on admin.lab.internal!
    _, login_adm = dexec(
        cids["Corp-Client"],
        "curl -s -w '\\n%{http_code}' --cacert /etc/lab-edge-ca.crt -c /tmp/admin.jar "
        "-H 'Content-Type: application/json' "
        "-d '{\"username\":\"netadmin\",\"password\":\"Lab79AdminPass!\",\"keepMeLoggedIn\":false}' "
        "https://auth.lab.internal/api/firstfactor",
    )
    adm_login_code = login_adm.splitlines()[-1].strip() if login_adm else ""
    rc_adm_app, out_adm_app = dexec(cids["Corp-Client"], "curl -sf --cacert /etc/lab-edge-ca.crt -b /tmp/admin.jar https://admin.lab.internal/api/config")
    (CAP_DIR / "authelia-admin-200.json").write_text(out_adm_app + "\n")
    jadm = json.loads(out_adm_app) if rc_adm_app == 0 and out_adm_app.startswith("{") else {}
    t5_ok = (
        adm_login_code == "200"
        and rc_adm_app == 0
        and jadm.get("remote_user") == "netadmin"
        and "netsec-admins" in jadm.get("remote_groups", "")
    )
    rec("T5_NETADMIN_SSO_ALLOWED_ON_ADMIN_200", t5_ok, f"login_http={adm_login_code}, remote_user={jadm.get('remote_user')}, groups={jadm.get('remote_groups')}")

    # TEST 6: Wire PCAP proves encrypted HTTPS :443 SSO traffic with zero cleartext password leakage
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "killall -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "authelia-edge-sso.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/authelia-edge.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_s = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/authelia-edge.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_s.strip()) if pcap_cnt_s.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    raw_pcap = pcap_local.read_bytes()
    cleartext_leak = (b"Lab79AdminPass!" in raw_pcap) or (b"Lab79UserPass!" in raw_pcap)
    t6_ok = pcap_pkts >= 60 and pcap_bytes > 15000 and not cleartext_leak
    rec("T6_WIRE_PCAP_ENCRYPTED_SSO_ZERO_LEAK", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_443_pkts={pcap_pkts}, cleartext_leak={cleartext_leak}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
