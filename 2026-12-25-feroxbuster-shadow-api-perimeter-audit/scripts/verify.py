#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Feroxbuster Shadow API Perimeter Audit Lab (Demo #67)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-feroxbuster-shadow-api-perimeter-audit")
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


def parse_ferox_ndjson(raw: str) -> list[dict]:
    items = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if obj.get("type") == "response":
                items.append(obj)
        except json.JSONDecodeError:
            continue
    return items


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Sec-Scanner", "Edge-FRR-FW", "DMZ-API-Gateway", "Internal-DB")}

    results = []
    log_lines = ["=== Feroxbuster v2.14.0 Shadow API & Perimeter Lockout Verification (Demo #67) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset Phase 1 exposed baseline & firewall counters
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(
        cids["DMZ-API-Gateway"],
        "cp /etc/nginx/nginx-phase1-exposed.conf /etc/nginx/nginx.conf && "
        "(nginx -s stop 2>/dev/null || true) && sleep 0.5 && nginx",
    )

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (DMZ HTTP audit wire)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/ferox-dmz.pcap")
    dexec(cids["Edge-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/ferox-dmz.pcap tcp port 80 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW blocks Sec-Scanner -> Internal-DB (:5432)
    rc_db, out_db = dexec(cids["Sec-Scanner"], "curl -sS --max-time 2 http://10.68.30.10:5432/ || true")
    _, fw_cnt = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '10.68.30.10' | head -n1")
    drop_pkts = int(fw_cnt.split()[0]) if fw_cnt and fw_cnt.split()[0].isdigit() else 0
    t1_ok = ("INTERNAL_DB_SECRET" not in out_db) and drop_pkts >= 1
    rec("T1_EDGE_FW_ISOLATES_INTERNAL_DB", t1_ok, f"secret_leaked={'INTERNAL_DB_SECRET' in out_db}, drop_pkts={drop_pkts}, rule='{fw_cnt}'")

    # TEST 2: Phase 1 Recursive Feroxbuster Audit Discovers Exposed Shadow APIs
    dexec(cids["Sec-Scanner"], "rm -f /tmp/ferox-phase1.json /tmp/ferox-phase2.json")
    rc_f1, out_f1 = dexec(
        cids["Sec-Scanner"],
        "feroxbuster -u http://172.16.68.10 -w /etc/ferox-wordlist.txt "
        "--depth 2 --threads 8 --timeout 5 --silent --no-state --json -o /tmp/ferox-phase1.json",
    )
    _, raw_p1 = dexec(cids["Sec-Scanner"], "cat /tmp/ferox-phase1.json")
    (CAP_DIR / "ferox-phase1.ndjson").write_text(raw_p1 + "\n")
    p1_items = parse_ferox_ndjson(raw_p1)
    p1_urls = sorted({it.get("url", "") for it in p1_items if it.get("status") in (200, 301)})
    expected_shadow = {
        "http://172.16.68.10/internal/debug",
        "http://172.16.68.10/internal/metrics",
        "http://172.16.68.10/admin/tokens",
        "http://172.16.68.10/backup/db.sql",
    }
    found_shadow = sorted(expected_shadow.intersection(p1_urls))
    t2_ok = rc_f1 == 0 and len(found_shadow) == 4
    rec("T2_PHASE1_RECURSIVE_SHADOW_DISCOVERY", t2_ok, f"rc={rc_f1}, total_200_301={len(p1_urls)}, shadow_found={len(found_shadow)}/4 ({found_shadow})")

    # TEST 3: Confirm Live Sensitive Payloads Exposed on Shadow Routes in Phase 1
    _, dbg_body = dexec(cids["Sec-Scanner"], "curl -sS http://172.16.68.10/internal/debug")
    _, tok_body = dexec(cids["Sec-Scanner"], "curl -sS http://172.16.68.10/admin/tokens")
    _, bak_body = dexec(cids["Sec-Scanner"], "curl -sS http://172.16.68.10/backup/db.sql")
    t3_ok = (
        "EXPOSED_SHADOW_DEBUG_67" in dbg_body
        and "EXPOSED_SHADOW_TOKEN_67" in tok_body
        and "EXPOSED_SHADOW_BACKUP_67" in bak_body
    )
    rec("T3_PHASE1_SENSITIVE_PAYLOADS_VERIFIED", t3_ok, f"debug={dbg_body!r}, token={tok_body!r}, backup={bak_body!r}")

    # TEST 4: Apply Phase 2 Hardened NGINX Lockout & Re-Scan with Feroxbuster
    dexec(
        cids["DMZ-API-Gateway"],
        "cp /etc/nginx/nginx-phase2-hardened.conf /etc/nginx/nginx.conf && nginx -t && nginx -s reload",
    )
    time.sleep(0.5)
    rc_f2, out_f2 = dexec(
        cids["Sec-Scanner"],
        "feroxbuster -u http://172.16.68.10 -w /etc/ferox-wordlist.txt "
        "--depth 2 --threads 8 --timeout 5 --silent --no-state --json -o /tmp/ferox-phase2.json",
    )
    _, raw_p2 = dexec(cids["Sec-Scanner"], "cat /tmp/ferox-phase2.json")
    (CAP_DIR / "ferox-phase2.ndjson").write_text(raw_p2 + "\n")
    p2_items = parse_ferox_ndjson(raw_p2)
    p2_urls = sorted({it.get("url", "") for it in p2_items if it.get("status") in (200, 301)})
    p2_shadow = sorted(expected_shadow.intersection(p2_urls))
    t4_ok = (
        rc_f2 == 0
        and len(p2_shadow) == 0
        and "http://172.16.68.10/health" in p2_urls
        and set(p2_urls).issubset({"http://172.16.68.10/", "http://172.16.68.10/health"})
    )
    rec("T4_PHASE2_LOCKOUT_ZERO_SHADOW_APIS", t4_ok, f"rc={rc_f2}, p2_urls={p2_urls}, shadow_remaining={len(p2_shadow)} (4 -> 0!)")

    # TEST 5: Verify Public Endpoints Stay 200 OK While Every Shadow Route Returns 404
    _, root_code = dexec(cids["Sec-Scanner"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.68.10/")
    _, hlth_code = dexec(cids["Sec-Scanner"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.68.10/health")
    _, dbg_code = dexec(cids["Sec-Scanner"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.68.10/internal/debug")
    _, tok_code = dexec(cids["Sec-Scanner"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.68.10/admin/tokens")
    _, bak_code = dexec(cids["Sec-Scanner"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.68.10/backup/db.sql")
    t5_ok = (root_code == "200" and hlth_code == "200" and dbg_code == "404" and tok_code == "404" and bak_code == "404")
    rec("T5_PUBLIC_200_AND_SHADOW_404", t5_ok, f"/={root_code}, /health={hlth_code}, /internal/debug={dbg_code}, /admin/tokens={tok_code}, /backup/db.sql={bak_code}")

    # TEST 6: Flush & Verify Live Wire PCAP on Edge-FRR-FW eth1
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "ferox-dmz-audit.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/ferox-dmz.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/ferox-dmz.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = pcap_pkts >= 50 and pcap_bytes > 4000
    rec("T6_WIRE_PCAP_AUDIT_CAPTURED", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_80_pkts={pcap_pkts}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
