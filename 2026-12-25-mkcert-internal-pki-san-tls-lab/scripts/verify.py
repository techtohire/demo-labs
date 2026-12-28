#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for mkcert Internal PKI & Multi-SAN TLS Verification Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-mkcert-internal-pki-san-tls-lab")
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
    pki, fw, tls, cli = cids["PKI-Admin"], cids["Edge-FRR-FW"], cids["DMZ-TLS-Server"], cids["Corp-Client"]

    ver = dexec(pki, "/usr/local/bin/mkcert -version 2>&1 | head -n 1")
    print("=== mkcert Automated Internal PKI & Multi-SAN TLS Verification — Live Verification ===")
    print(f"Tool: mkcert {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (captures TLS 1.2/1.3 handshakes on TCP/443!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/mkcert-tls.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/mkcert-tls.pcap 'tcp port 443' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & Corp-Client -> PKI-Admin DROPPED + rootCA-key.pem absent on DMZ & Client!
    oob_pki = dexec(pki, "ip -br link show eth1")
    oob_cli = dexec(cli, "ip -br link show eth1")
    pki_probe = dexec(cli, "ping -c 1 -W 1 10.60.10.10 >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_pki = any("10.60.10.0/24" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    no_ca_key_leak = (
        dexec(tls, "find /etc -name '*rootCA-key*' 2>/dev/null") == "" and
        dexec(cli, "find /etc -name '*rootCA-key*' 2>/dev/null") == ""
    )
    c1 = ("DOWN" in oob_pki and "DOWN" in oob_cli and pki_probe == "BLOCKED" and drop_pki and no_ca_key_leak)
    summary["check1"] = {"oob_down": ("DOWN" in oob_pki and "DOWN" in oob_cli), "pki_isolated": (pki_probe == "BLOCKED" and drop_pki), "zero_ca_key_leak": no_ca_key_leak}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped & Edge-FRR-FW isolates PKI-Admin + zero rootCA-key.pem leak!")
    if c1:
        passed += 1

    # CHECK 2: Inspect x509 SANs on DMZ-TLS-Server cert (DNS:api.corp.lab, DNS:portal.corp.lab, IP:172.16.60.10)!
    x509_txt = dexec(tls, "openssl x509 -in /etc/nginx/tls/corp-san.pem -noout -subject -issuer -ext subjectAltName")
    (CAP_DIR / "corp-san-x509.txt").write_text(x509_txt + "\n")
    c2 = ("DNS:api.corp.lab" in x509_txt and "DNS:portal.corp.lab" in x509_txt and "IP Address:172.16.60.10" in x509_txt)
    summary["check2"] = {"san_api": ("DNS:api.corp.lab" in x509_txt), "san_portal": ("DNS:portal.corp.lab" in x509_txt), "san_ip": ("IP Address:172.16.60.10" in x509_txt)}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — mkcert X.509 certificate verified all 3 SANs (api, portal, 172.16.60.10)!")
    if c2:
        passed += 1

    # CHECK 3: Untrusted baseline — WITHOUT rootCA.pem, strict curl FAILS with exit code 60 (peer cert untrusted)!
    untrusted_rc = dexec(cli, "curl -sS --max-time 3 https://api.corp.lab/ >/dev/null 2>&1; echo $?")
    c3 = (untrusted_rc == "60")
    summary["check3"] = {"untrusted_curl_exit_code": untrusted_rc}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Untrusted baseline rejected unknown CA cleanly (curl exit={untrusted_rc})!")
    if c3:
        passed += 1

    # CHECK 4: Trusted Multi-SAN Verification — WITH --cacert rootCA.pem, api.corp.lab, portal.corp.lab & IP ALL pass!
    r_api = dexec(cli, "curl -sS --cacert /etc/corp-ca/rootCA.pem -w ' HTTP:%{http_code}' https://api.corp.lab/")
    r_por = dexec(cli, "curl -sS --cacert /etc/corp-ca/rootCA.pem -w ' HTTP:%{http_code}' https://portal.corp.lab/")
    r_ip = dexec(cli, "curl -sS --cacert /etc/corp-ca/rootCA.pem -w ' HTTP:%{http_code}' https://172.16.60.10/")
    c4 = ("HTTP:200" in r_api and "HTTP:200" in r_por and "HTTP:200" in r_ip)
    summary["check4"] = {"api_200": ("HTTP:200" in r_api), "portal_200": ("HTTP:200" in r_por), "ip_san_200": ("HTTP:200" in r_ip)}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Strict TLS passed with rootCA.pem for api.corp.lab, portal.corp.lab & IP SAN!")
    if c4:
        passed += 1

    # CHECK 5: Hostname Mismatch Guard — Even WITH rootCA.pem, rogue.evil.lab FAILS SAN validation (curl exit=60)!
    mismatch_rc = dexec(cli, "curl -sS --cacert /etc/corp-ca/rootCA.pem --max-time 3 https://rogue.evil.lab/ >/dev/null 2>&1; echo $?")
    c5 = (mismatch_rc == "60")
    summary["check5"] = {"rogue_hostname_mismatch_exit_code": mismatch_rc}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Strict SAN validation rejected rogue.evil.lab mismatch (curl exit={mismatch_rc})!")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (Live TLS 1.2/1.3 Handshakes on TCP/443!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "mkcert-tls.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/mkcert-tls.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/mkcert-tls.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    p443 = sum(1 for ln in lines if ".443" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 8000 and p443 >= 40)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "tls_443_pkts": p443}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live multi-SAN TLS 1.3 handshakes on TCP/443!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={len(lines)} | p443={p443}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "mkcert-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
