#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Traefik v3.8.3 mTLS, IPAllowList & RateLimit Lab (Demo #69)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-traefik-edge-mtls-ipallowlist-ratelimit")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Client", "Guest-Untrusted", "Traefik-Edge-GW", "Backend-API")}

    results = []
    log_lines = ["=== Traefik v3.8.3 Zero-Trust mTLS, IPAllowList & RateLimit Verification (Demo #69) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset firewall counters
    dexec(cids["Traefik-Edge-GW"], "/etc/edge-firewall.sh")

    # Start packet-buffered tcpdump on Traefik-Edge-GW eth0 (encrypted mTLS client wire :443)
    dexec(cids["Traefik-Edge-GW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/traefik-mtls.pcap")
    dexec(cids["Traefik-Edge-GW"], "nohup tcpdump -U -i eth0 -w /tmp/traefik-mtls.pcap tcp port 443 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Anti-Bypass L3 DROP prevents BOTH Corp-Client & Guest-Untrusted from hitting Backend-API (:8080) directly
    rc_c_byp, _ = dexec(cids["Corp-Client"], "curl -sS --max-time 2 http://172.16.70.10:8080/api")
    rc_g_byp, _ = dexec(cids["Guest-Untrusted"], "curl -sS --max-time 2 http://172.16.70.10:8080/api")
    _, fw_drops = dexec(cids["Traefik-Edge-GW"], "iptables-nft -L FORWARD -v -n | grep 'dpt:8080' | grep DROP")
    drop_sum = sum(int(ln.split()[0]) for ln in fw_drops.splitlines() if ln.strip() and ln.split()[0].isdigit())
    t1_ok = rc_c_byp != 0 and rc_g_byp != 0 and drop_sum >= 2
    rec("T1_ANTI_BYPASS_BLOCKS_DIRECT_BACKEND", t1_ok, f"corp_rc={rc_c_byp}, guest_rc={rc_g_byp}, fw_drop_pkts={drop_sum}")

    # TEST 2: Strict mTLS rejects Corp-Client without client certificate
    rc_nocert, out_nocert = dexec(
        cids["Corp-Client"],
        "curl -sS --max-time 3 --cacert /etc/lab-certs/ca.crt https://10.70.10.1:443/api",
    )
    t2_ok = rc_nocert != 0 and ("TRAEFIK_PROTECTED_BACKEND_69" not in out_nocert)
    rec("T2_MTLS_REJECTS_MISSING_CLIENT_CERT", t2_ok, f"rc={rc_nocert}, detail={out_nocert[:90]!r}")

    # TEST 3: IPAllowList returns HTTP 403 Forbidden to Guest-Untrusted (10.70.30.10) EVEN WITH valid client cert!
    rc_guest, code_guest = dexec(
        cids["Guest-Untrusted"],
        "curl -sS --max-time 3 -o /dev/null -w '%{http_code}' "
        "--cacert /etc/lab-certs/ca.crt --cert /etc/lab-certs/client.crt --key /etc/lab-certs/client.key "
        "https://10.70.30.1:443/api",
    )
    t3_ok = rc_guest == 0 and code_guest == "403"
    rec("T3_IPALLOWLIST_BLOCKS_GUEST_403_WITH_CERT", t3_ok, f"guest_ip=10.70.30.10, http_code={code_guest}")

    # TEST 4: Authorized Corp-Client (10.70.10.10) with valid mTLS cert gets HTTP 200 + backend payload + security headers
    rc_ok, out_ok = dexec(
        cids["Corp-Client"],
        "curl -sSi --max-time 3 "
        "--cacert /etc/lab-certs/ca.crt --cert /etc/lab-certs/client.crt --key /etc/lab-certs/client.key "
        "https://10.70.10.1:443/api/v1/status",
    )
    (CAP_DIR / "corp-mtls-response.txt").write_text(out_ok + "\n")
    low = out_ok.lower()
    t4_ok = (
        rc_ok == 0
        and ("http/2 200" in low or "200 ok" in low)
        and "TRAEFIK_PROTECTED_BACKEND_69" in out_ok
        and "x-frame-options: deny" in low
        and "x-content-type-options: nosniff" in low
        and "strict-transport-security:" in low
        and "x-edge-gateway: traefik-v3-zerotrust" in low
    )
    rec("T4_CORP_MTLS_200_AND_SEC_HEADERS", t4_ok, f"rc={rc_ok}, backend_ok={'TRAEFIK_PROTECTED_BACKEND_69' in out_ok}, headers_verified={t4_ok}")

    # TEST 5: Rapid burst from Corp-Client triggers Traefik rateLimit middleware (HTTP 429 Too Many Requests)
    rc_rl, out_rl = dexec(
        cids["Corp-Client"],
        "for i in 1 2 3 4 5 6 7 8 9 10; do "
        "curl -s -o /dev/null -w '%{http_code} ' "
        "--cacert /etc/lab-certs/ca.crt --cert /etc/lab-certs/client.crt --key /etc/lab-certs/client.key "
        "https://10.70.10.1:443/api/burst; done",
    )
    codes = out_rl.split()
    c200 = codes.count("200")
    c429 = codes.count("429")
    t5_ok = rc_rl == 0 and c200 >= 1 and c429 >= 2
    rec("T5_TRAEFIK_RATELIMIT_429_ENFORCED", t5_ok, f"codes={codes}, count_200={c200}, count_429={c429}")

    # TEST 6: Flush & inspect encrypted TLS :443 wire PCAP (proving 0 cleartext backend payload leak on client wire!)
    time.sleep(1.0)
    dexec(cids["Traefik-Edge-GW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "traefik-mtls-edge.pcap"
    subprocess.run(["docker", "cp", f"{cids['Traefik-Edge-GW']}:/tmp/traefik-mtls.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Traefik-Edge-GW"], "tcpdump -nn -r /tmp/traefik-mtls.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    cleartext_leak = b"TRAEFIK_PROTECTED_BACKEND_69" in pcap_local.read_bytes()
    t6_ok = pcap_pkts >= 60 and pcap_bytes > 5000 and not cleartext_leak
    rec("T6_WIRE_PCAP_ENCRYPTED_MTLS_ZERO_LEAK", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tls_443_pkts={pcap_pkts}, cleartext_leak={cleartext_leak}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
