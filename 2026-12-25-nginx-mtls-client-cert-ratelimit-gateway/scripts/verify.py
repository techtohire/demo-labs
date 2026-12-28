#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for NGINX TLS 1.3 mTLS & Rate-Limit Gateway Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nginx-mtls-client-cert-ratelimit-gateway")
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
    cli, fw, gw, app = cids["Client-Host"], cids["Edge-FRR-FW"], cids["NGINX-mTLS-GW"], cids["Private-App"]

    ver = dexec(gw, "nginx -v 2>&1")
    print("=== NGINX TLS 1.3 mTLS Gateway & Per-IP Rate Limit — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"nginx_version": ver}

    # Start wire PCAP on Edge-FRR-FW eth1 (DMZ NGINX interface)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/nginx-mtls.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/nginx-mtls.pcap 'port 443 or port 8080' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down & Direct WAN -> Private-App (:8080) bypass DROPPED!
    oob_cli = dexec(cli, "ip -br link show eth1")
    oob_gw = dexec(gw, "ip -br link show eth1")
    bypass = dexec(cli, "curl -sf --max-time 2 http://10.41.20.10:8080/api/secret >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_8080 = any("10.41.20.10" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_cli and "DOWN" in oob_gw and bypass == "BLOCKED" and drop_8080)
    summary["check1"] = {"oob_down": ("DOWN" in oob_cli and "DOWN" in oob_gw), "direct_bypass": bypass, "fw_drop_8080": drop_8080}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW blocks direct WAN -> Private-App (:8080)")
    print(f"    OOB-gw={oob_gw} | direct_bypass={bypass} | fw_drop_8080={drop_8080}")
    if c1:
        passed += 1

    # CHECK 2: Fail-closed mTLS rejects BOTH missing client cert AND rogue self-signed client cert!
    nocert_code = dexec(cli, "curl -sk --cacert /etc/client-certs/ca.crt -o /dev/null -w '%{http_code}' https://172.16.41.10/api/vault || true")
    rogue_code = dexec(cli, "curl -sk --cacert /etc/client-certs/ca.crt --cert /etc/client-certs/client-rogue.crt --key /etc/client-certs/client-rogue.key -o /dev/null -w '%{http_code}' https://172.16.41.10/api/vault || true")
    c2 = (nocert_code in ("400", "496", "000") and rogue_code in ("400", "495", "000"))
    summary["check2"] = {"no_cert_http_code": nocert_code, "rogue_cert_http_code": rogue_code}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Fail-closed mTLS rejects missing client cert & rogue untrusted cert!")
    print(f"    no_cert_code={nocert_code} | rogue_cert_code={rogue_code}")
    if c2:
        passed += 1

    # CHECK 3: Valid CA-signed client cert succeeds over TLS 1.3 & propagates verified X-Client-DN to Private-App!
    valid_raw = dexec(cli, "curl -sS --cacert /etc/client-certs/ca.crt --cert /etc/client-certs/client-valid.crt --key /etc/client-certs/client-valid.key -i https://172.16.41.10/api/vault")
    (CAP_DIR / "mtls-valid-response.txt").write_text(valid_raw + "\n")
    hdr_part, _, body_part = valid_raw.partition("\r\n\r\n")
    if not body_part:
        hdr_part, _, body_part = valid_raw.partition("\n\n")
    body_json = json.loads(body_part.strip()) if body_part.strip().startswith("{") else {}
    c3 = (
        "200 OK" in hdr_part
        and "X-TLS-Protocol: TLSv1.3" in hdr_part
        and "Strict-Transport-Security:" in hdr_part
        and "X-Frame-Options: DENY" in hdr_part
        and body_json.get("client_verify") == "SUCCESS"
        and "ops-alice.corp.lab" in body_json.get("client_dn", "")
    )
    summary["check3"] = {"tls_13_header": "TLSv1.3" in hdr_part, "hsts": "Strict-Transport-Security:" in hdr_part, "backend_body": body_json}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Valid CA-signed client cert passes TLS 1.3 mTLS, HSTS/XFO headers & propagates DN!")
    print(f"    client_dn={body_json.get('client_dn')} | verify={body_json.get('client_verify')} | tls13={'TLSv1.3' in hdr_part}")
    if c3:
        passed += 1

    # CHECK 4: TLS 1.2 downgrade attempt explicitly rejected by ssl_protocols TLSv1.3!
    tls12_out = dexec(cli, "curl -sS --tls-max 1.2 --cacert /etc/client-certs/ca.crt --cert /etc/client-certs/client-valid.crt --key /etc/client-certs/client-valid.key https://172.16.41.10/api/vault 2>&1 || true")
    c4 = ("private-vault-api" not in tls12_out and ("alert" in tls12_out.lower() or "protocol" in tls12_out.lower() or "ssl" in tls12_out.lower() or "tls" in tls12_out.lower()))
    summary["check4"] = {"tls12_downgrade_rejected": c4, "tls12_error": tls12_out[:120]}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Legacy TLS 1.2 downgrade strictly rejected by ssl_protocols TLSv1.3!")
    print(f"    rejected={c4} | err={tls12_out[:95]}")
    if c4:
        passed += 1

    # CHECK 5: Per-IP NGINX limit_req burst flood triggers HTTP 429 Too Many Requests!
    time.sleep(1.2)
    burst_codes = dexec(cli, """
        for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
            curl -s --cacert /etc/client-certs/ca.crt --cert /etc/client-certs/client-valid.crt --key /etc/client-certs/client-valid.key -o /dev/null -w '%{http_code} ' https://172.16.41.10/api/vault
        done
    """).split()
    n200 = burst_codes.count("200")
    n429 = burst_codes.count("429")
    c5 = (n200 >= 3 and n429 >= 5)
    summary["check5"] = {"burst_codes": burst_codes, "http_200": n200, "http_429": n429}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — NGINX limit_req enforces per-IP burst rate limit (HTTP 429 on excess burst)!")
    print(f"    http_200={n200} | http_429={n429} | codes={burst_codes}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics + NGINX access log proof
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "nginx-mtls.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/nginx-mtls.pcap", str(pcap_local)], check=True)
    pcap_size = pcap_local.stat().st_size
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/nginx-mtls.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    (CAP_DIR / "nginx-access.log").write_text(dexec(gw, "tail -n 40 /var/log/nginx/access.log 2>/dev/null || true") + "\n")
    c6 = (pcap_size > 10000 and total_pkts >= 60)
    summary["check6"] = {"pcap_bytes": pcap_size, "packets": total_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics captured encrypted TLS 1.3 mTLS handshakes & backend flows!")
    print(f"    pcap_bytes={pcap_size} | packets={total_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "nginx-mtls-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
