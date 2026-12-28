#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for tlsx Weak-Cipher & TLS 1.3 Perimeter Audit Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-tlsx-weak-cipher-tls13-perimeter-audit")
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


def parse_json_line(raw: str) -> dict:
    for ln in raw.splitlines():
        ln = ln.strip()
        if ln.startswith("{") and ln.endswith("}"):
            try:
                return json.loads(ln)
            except Exception:
                pass
    return {}


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    aud, fw, web = cids["TLS-Auditor"], cids["Edge-FRR-FW"], cids["DMZ-Web"]

    ver = dexec(aud, "tlsx -version 2>&1 | tail -n 2")
    print("=== tlsx Weak-Cipher & TLS 1.3 Perimeter Audit — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ HTTPS interface)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/tlsx-audit.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/tlsx-audit.pcap 'tcp port 443' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down & Edge-FRR-FW drops direct WAN -> Internal-Admin (:8443)
    oob_aud = dexec(aud, "ip -br link show eth1")
    oob_web = dexec(web, "ip -br link show eth1")
    bypass = dexec(aud, "curl -sk --max-time 2 https://10.43.20.10:8443/ >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_8443 = any("10.43.20.10" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_aud and "DOWN" in oob_web and bypass == "BLOCKED" and drop_8443)
    summary["check1"] = {"oob_down": ("DOWN" in oob_aud and "DOWN" in oob_web), "wan_to_internal_8443": bypass, "fw_drop_8443": drop_8443}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops direct WAN -> Internal-Admin (:8443)")
    print(f"    OOB-aud={oob_aud} | bypass={bypass} | fw_drop_8443={drop_8443}")
    if c1:
        passed += 1

    # CHECK 2: Phase 1 tlsx Audit against Weak DMZ-Web catches legacy TLS 1.1 & TLS 1.2 + self-signed cert!
    p1_raw = dexec(aud, "tlsx -silent -u 172.16.43.10:443 -tls-version -cipher -self-signed -ve -j")
    (CAP_DIR / "tlsx-phase1-weak.json").write_text(p1_raw + "\n")
    p1 = parse_json_line(p1_raw)
    p1_vers = p1.get("version_enum", [])
    p1_self = bool(p1.get("self_signed", False))
    p1_cipher = p1.get("cipher", "")
    c2 = ("tls11" in p1_vers and "tls12" in p1_vers and "tls13" not in p1_vers and p1_self)
    summary["check2"] = {"phase1_versions": p1_vers, "phase1_cipher": p1_cipher, "phase1_self_signed": p1_self, "subject_cn": p1.get("subject_cn")}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 tlsx catches deprecated TLS 1.1/1.2 + self-signed cert on DMZ-Web!")
    print(f"    versions={p1_vers} | cipher={p1_cipher} | self_signed={p1_self} | cn={p1.get('subject_cn')}")
    if c2:
        passed += 1

    # CHECK 3: Verify Phase 1 weak CBC cipher & explicit TLS 1.1 probe connectivity
    p1_tls11 = parse_json_line(dexec(aud, "tlsx -silent -u 172.16.43.10:443 -min-version tls11 -max-version tls11 -tls-version -cipher -j"))
    c3 = (p1_tls11.get("tls_version") == "tls11" and "CBC" in p1_tls11.get("cipher", ""))
    summary["check3"] = {"tls11_negotiated": p1_tls11.get("tls_version"), "tls11_cipher": p1_tls11.get("cipher")}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Explicit TLS 1.1 weak CBC cipher handshake confirmed vulnerable in Phase 1!")
    print(f"    tls11_version={p1_tls11.get('tls_version')} | weak_cipher={p1_tls11.get('cipher')}")
    if c3:
        passed += 1

    # CHECK 4: Deploy Phase 2 Hardened TLS 1.3 + CA-Signed SAN Cert & Re-Audit with tlsx!
    print("    -> Deploying Phase 2 Hardened TLS 1.3 + Corp-Enterprise-CA cert (nginx-hardened.conf)...")
    dexec(web, "nginx -s stop 2>/dev/null || true; sleep 1.0; kill -9 $(pidof nginx) 2>/dev/null || true; rm -f /run/nginx.pid; nginx -c /etc/nginx/nginx-hardened.conf")
    time.sleep(1.5)
    p2_raw = dexec(aud, "tlsx -silent -u 172.16.43.10:443 -tls-version -cipher -ve -j")
    (CAP_DIR / "tlsx-phase2-hardened.json").write_text(p2_raw + "\n")
    p2 = parse_json_line(p2_raw)
    p2_vers = p2.get("version_enum", [])
    p2_cipher = p2.get("cipher", "")
    p2_issuer = p2.get("issuer_cn", "")
    p2_subject = p2.get("subject_cn", "")
    ca_signed_ok = (p2_issuer == "Corp-Enterprise-Root-CA" and p2_subject == "portal.corp.lab" and p2_issuer != p2_subject)
    c4 = (
        p2_vers == ["tls13"]
        and ca_signed_ok
        and ("GCM" in p2_cipher or "CHACHA20" in p2_cipher)
        and "portal.corp.lab" in p2.get("subject_an", [])
    )
    summary["check4"] = {"phase2_versions": p2_vers, "phase2_cipher": p2_cipher, "ca_signed_distinct_issuer": ca_signed_ok, "subject_cn": p2_subject, "issuer_cn": p2_issuer, "subject_an": p2.get("subject_an")}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 hardened DMZ enforces TLS 1.3 ONLY, AEAD cipher & CA-signed SAN!")
    print(f"    versions={p2_vers} | cipher={p2_cipher} | issuer={p2_issuer} | subject={p2_subject} | san={p2.get('subject_an')}")
    if c4:
        passed += 1

    # CHECK 5: Verify TLS 1.1/1.2 probes now FAIL cleanly & HSTS HTTPS 200 OK works over TLS 1.3
    p2_tls12 = dexec(aud, "tlsx -silent -u 172.16.43.10:443 -min-version tls11 -max-version tls12 -j")
    hsts_out = dexec(aud, "curl -sk -i https://172.16.43.10/")
    c5 = (not parse_json_line(p2_tls12) and "200 OK" in hsts_out and "Strict-Transport-Security:" in hsts_out)
    summary["check5"] = {"legacy_tls_blocked": not parse_json_line(p2_tls12), "https_200_hsts": ("200 OK" in hsts_out and "Strict-Transport-Security:" in hsts_out)}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Legacy TLS 1.1/1.2 probes rejected (0 hits) while TLS 1.3 + HSTS serves 200 OK!")
    print(f"    legacy_blocked={summary['check5']['legacy_tls_blocked']} | hsts_200={summary['check5']['https_200_hsts']}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW DMZ interface
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "tlsx-audit.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/tlsx-audit.pcap", str(pcap_local)], check=True)
    pcap_size = pcap_local.stat().st_size
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/tlsx-audit.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (pcap_size > 10000 and total_pkts >= 50)
    summary["check6"] = {"pcap_bytes": pcap_size, "tls_packets": total_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics captured Phase 1 weak & Phase 2 TLS 1.3 audit handshakes!")
    print(f"    pcap_bytes={pcap_size} | tls_packets={total_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "tlsx-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
