#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Squid Zero-Trust Egress Forward Proxy & Domain Allowlist Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-squid-egress-allowlist-proxy-acl")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def get_cids() -> dict:
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    client, fw, proxy, wan = cids["Corp-Client"], cids["Edge-FRR-FW"], cids["DMZ-Squid-Proxy"], cids["WAN-Sim-Targets"]

    ver = dexec(proxy, "squid -v 2>&1 | head -n 1")
    print("=== Squid Zero-Trust Egress Forward Proxy & Domain Allowlist — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ proxy link: TCP/3128 & TCP/80!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/squid-egress.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/squid-egress.pcap 'tcp port 3128 or tcp port 80' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down & Direct Corp-Client -> WAN (198.51.100.10:80) bypass DROPPED!
    oob_client = dexec(client, "ip -br link show eth1")
    oob_proxy = dexec(proxy, "ip -br link show eth1")
    direct = dexec(client, "curl -sf --max-time 2 http://198.51.100.10/bypass >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_wan = any("198.51.100.0/24" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_client and "DOWN" in oob_proxy and direct == "BLOCKED" and drop_wan)
    summary["check1"] = {"oob_down": ("DOWN" in oob_client and "DOWN" in oob_proxy), "direct_wan_bypass": direct, "fw_drop_wan": drop_wan}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops direct Corp-Client -> WAN (:80) bypass!")
    print(f"    OOB-proxy={oob_proxy} | direct_bypass={direct} | fw_drop_wan={drop_wan}")
    if c1:
        passed += 1

    # CHECK 2: Allowlisted domains (updates.corp.lab & api.trusted.lab) PASS via Squid (:3128) with Via + XFF headers!
    r1_raw = dexec(client, "curl -sS -x http://172.16.45.10:3128 http://updates.corp.lab/v1/patches")
    r2_raw = dexec(client, "curl -sS -x http://172.16.45.10:3128 http://api.trusted.lab/v2/health")
    r1 = json.loads(r1_raw) if r1_raw.startswith("{") else {}
    r2 = json.loads(r2_raw) if r2_raw.startswith("{") else {}
    c2 = (
        r1.get("target_host") == "updates.corp.lab"
        and "squid-egress-gw.corp.lab" in r1.get("via_header", "")
        and "10.45.10.10" in r1.get("x_forwarded_for", "")
        and r2.get("target_host") == "api.trusted.lab"
    )
    summary["check2"] = {"updates_resp": r1, "api_resp": r2}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Allowlisted domains passed Squid (:3128) with Via & X-Forwarded-For attribution!")
    print(f"    updates_via='{r1.get('via_header')}' | xff='{r1.get('x_forwarded_for')}' | api_host={r2.get('target_host')}")
    if c2:
        passed += 1

    # CHECK 3: Unlisted C2 & shadow exfiltration domains BLOCKED with HTTP 403 Forbidden (0 WAN hits)!
    c2_code = dexec(client, "curl -sS -o /dev/null -w '%{http_code}' -x http://172.16.45.10:3128 http://evil-c2.attacker.lab/beacon")
    exfil_code = dexec(client, "curl -sS -o /dev/null -w '%{http_code}' -x http://172.16.45.10:3128 http://exfil.shadow.lab/dump")
    wan_stats = json.loads(dexec(wan, "curl -sf http://127.0.0.1:80/__stats"))
    hits = wan_stats.get("host_hits", {})
    c3 = (
        c2_code == "403"
        and exfil_code == "403"
        and hits.get("evil-c2.attacker.lab", 0) == 0
        and hits.get("exfil.shadow.lab", 0) == 0
        and hits.get("updates.corp.lab", 0) >= 1
    )
    summary["check3"] = {"c2_http_code": c2_code, "exfil_http_code": exfil_code, "wan_host_hits": hits}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Unlisted C2 & exfil domains blocked (HTTP 403) with 0 WAN hits!")
    print(f"    evil_c2={c2_code} | exfil_shadow={exfil_code} | wan_hits={hits}")
    if c3:
        passed += 1

    # CHECK 4: Dangerous HTTP methods (DELETE) & Non-SSL CONNECT tunnel (:22) DENIED with HTTP 403!
    del_code = dexec(client, "curl -sS -o /dev/null -w '%{http_code}' -X DELETE -x http://172.16.45.10:3128 http://updates.corp.lab/v1/patches")
    ssh_tunnel = dexec(client, "curl -sS -o /dev/null -w '%{http_code}' -p -x http://172.16.45.10:3128 http://updates.corp.lab:22/ 2>/dev/null || true")
    # Explicit CONNECT to port 22 via raw HTTP proxy request guarantees deterministic 403 check!
    conn22 = dexec(
        client,
        "printf 'CONNECT updates.corp.lab:22 HTTP/1.1\\r\\nHost: updates.corp.lab:22\\r\\n\\r\\n' | nc -w 2 172.16.45.10 3128 | head -n 1",
    )
    c4 = (del_code == "403" and "403" in conn22)
    summary["check4"] = {"delete_http_code": del_code, "connect_port22_status": conn22}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Forbidden DELETE method & non-SSL CONNECT :22 tunnel blocked (HTTP 403)!")
    print(f"    DELETE_code={del_code} | CONNECT_22='{conn22}'")
    if c4:
        passed += 1

    # CHECK 5: Squid access.log forensic audit confirms both TCP_MISS/200 allows and TCP_DENIED/403 blocks!
    time.sleep(1)
    access_log = dexec(proxy, "cat /var/log/squid/access.log")
    (CAP_DIR / "squid-access.log").write_text(access_log + "\n")
    has_200 = ("TCP_MISS/200" in access_log and "updates.corp.lab" in access_log)
    has_403 = ("TCP_DENIED/403" in access_log and "evil-c2.attacker.lab" in access_log)
    c5 = (has_200 and has_403)
    summary["check5"] = {"has_tcp_miss_200": has_200, "has_tcp_denied_403": has_403, "log_lines": len(access_log.splitlines())}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Squid access.log proves TCP_MISS/200 allows & TCP_DENIED/403 blocks!")
    print(f"    log_lines={len(access_log.splitlines())} | has_200={has_200} | has_403={has_403}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (DMZ proxy link: TCP/3128 + TCP/80)!
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "squid-egress.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/squid-egress.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/squid-egress.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    p3128 = sum(1 for ln in pcap_dump.splitlines() if ".3128:" in ln or ".3128 " in ln)
    p80 = sum(1 for ln in pcap_dump.splitlines() if ".80:" in ln or ".80 " in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 2000 and total_pkts >= 20 and p3128 >= 10 and p80 >= 6)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "port3128_pkts": p3128, "port80_pkts": p80}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics confirms proxy TCP/3128 & upstream TCP/80 flows!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | p3128={p3128} | p80={p80}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "squid-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
