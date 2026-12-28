#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for dnsx Split-Horizon DNS Recon & Hardening Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-dnsx-split-horizon-dns-recon-audit")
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


def parse_dnsx_jsonl(raw: str) -> list:
    rows = []
    for ln in raw.splitlines():
        ln = ln.strip()
        if ln.startswith("{") and ln.endswith("}"):
            try:
                rows.append(json.loads(ln))
            except Exception:
                pass
    return rows


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    scan, fw, dmz, intl = cids["Audit-Scanner"], cids["Edge-FRR-FW"], cids["DMZ-DNS"], cids["Internal-DNS"]

    ver = dexec(scan, "dnsx -version 2>&1 | tail -n 2")
    print("=== dnsx Split-Horizon DNS Recon & Hardening Audit — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"dnsx_version": ver}

    # Start wire PCAP on Edge-FRR-FW eth1 (DMZ interface, captures routed UDP/53 queries + responses)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/dnsx-audit.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/dnsx-audit.pcap 'port 53' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down + Firewall drops direct WAN -> Internal-DNS bypass
    oob_scan = dexec(scan, "ip -br link show eth1")
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    bypass = dexec(scan, "dig +time=2 +tries=1 @10.39.20.10 vault.corp.lab A +short || true")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_match = any("10.39.20.10" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_scan and "DOWN" in oob_dmz and "10.39.20.50" not in bypass and drop_match)
    summary["check1"] = {"oob_down": ("DOWN" in oob_scan and "DOWN" in oob_dmz), "wan_to_internal_dns_blocked": drop_match}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops direct WAN -> Internal-DNS (10.39.20.10:53)")
    print(f"    OOB-scan={oob_scan} | wan_bypass_blocked={drop_match}")
    if c1:
        passed += 1

    # CHECK 2: Phase 1 dnsx Audit against Leaky DMZ-DNS catches ALL 7 records (3 public + 4 internal/TXT leaks!)
    p1_raw = dexec(scan, "dnsx -silent -l /etc/wordlist.txt -r 172.16.39.10:53 -a -txt -resp -json")
    (CAP_DIR / "dnsx-phase1-leaky.jsonl").write_text(p1_raw + "\n")
    p1_rows = parse_dnsx_jsonl(p1_raw)
    p1_hosts = sorted({r.get("host", "") for r in p1_rows})
    p1_rfc1918 = sorted({r["host"] for r in p1_rows if any(ip.startswith("10.39.20.") for ip in r.get("a", []))})
    p1_txt_leak = any("lab-leak-39" in " ".join(r.get("txt", [])) for r in p1_rows)
    c2 = (len(p1_hosts) == 7 and len(p1_rfc1918) == 4 and p1_txt_leak)
    summary["check2"] = {"phase1_resolved_hosts": p1_hosts, "phase1_rfc1918_leaks": p1_rfc1918, "phase1_txt_leak": p1_txt_leak}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 dnsx audit catches 7/7 hosts incl. 4 RFC-1918 leaks & debug TXT token!")
    print(f"    resolved={len(p1_hosts)} | rfc1918_leaks={p1_rfc1918} | txt_leak={p1_txt_leak}")
    if c2:
        passed += 1

    # CHECK 3: Verify exact leaked internal IPs & TXT payload detected by dnsx JSON output
    leaked_map = {r["host"]: r.get("a", []) for r in p1_rows if r["host"] in p1_rfc1918}
    c3 = (
        leaked_map.get("vault.corp.lab") == ["10.39.20.50"]
        and leaked_map.get("db-prod.corp.lab") == ["10.39.20.51"]
        and leaked_map.get("k8s-api.corp.lab") == ["10.39.20.52"]
        and leaked_map.get("debug.corp.lab") == ["10.39.20.53"]
    )
    summary["check3"] = {"leaked_map": leaked_map}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Exact RFC-1918 shadow map extracted via dnsx JSON telemetry")
    print(f"    leaked_map={leaked_map}")
    if c3:
        passed += 1

    # CHECK 4: Apply Phase 2 Hardened Split-Horizon DMZ View & Re-Run dnsx (7 -> 3 hosts, 0 RFC-1918 leaks!)
    print("    -> Applying Phase 2 Hardened Split-Horizon DMZ config (dnsmasq-hardened.conf)...")
    dexec(dmz, "kill $(pidof dnsmasq) 2>/dev/null || true; sleep 0.5; dnsmasq -C /etc/dnsmasq-hardened.conf")
    time.sleep(1)
    p2_raw = dexec(scan, "dnsx -silent -l /etc/wordlist.txt -r 172.16.39.10:53 -a -txt -resp -json")
    (CAP_DIR / "dnsx-phase2-hardened.jsonl").write_text(p2_raw + "\n")
    p2_rows = parse_dnsx_jsonl(p2_raw)
    p2_hosts = sorted({r.get("host", "") for r in p2_rows})
    p2_rfc1918 = sorted({r["host"] for r in p2_rows if any(ip.startswith("10.39.20.") for ip in r.get("a", []))})
    p2_txt_leak = any("lab-leak-39" in " ".join(r.get("txt", [])) for r in p2_rows)
    c4 = (p2_hosts == ["api.corp.lab", "mail.corp.lab", "www.corp.lab"] and len(p2_rfc1918) == 0 and not p2_txt_leak)
    summary["check4"] = {"phase2_resolved_hosts": p2_hosts, "phase2_rfc1918_leaks": p2_rfc1918, "phase2_txt_leak": p2_txt_leak}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 hardened DMZ cuts exposure 7 -> 3 (0 RFC-1918 leaks, 0 TXT leaks!)")
    print(f"    phase2_hosts={p2_hosts} | rfc1918_leaks={len(p2_rfc1918)} | txt_leak={p2_txt_leak}")
    if c4:
        passed += 1

    # CHECK 5: Prove Internal Split-Horizon Resilience (Internal-DNS still resolves vault/db/k8s privately!)
    int_vault = dexec(intl, "dig +short @10.39.20.10 vault.corp.lab A")
    int_db = dexec(intl, "dig +short @10.39.20.10 db-prod.corp.lab A")
    int_k8s = dexec(intl, "dig +short @10.39.20.10 k8s-api.corp.lab A")
    c5 = (int_vault == "10.39.20.50" and int_db == "10.39.20.51" and int_k8s == "10.39.20.52")
    summary["check5"] = {"internal_vault": int_vault, "internal_db": int_db, "internal_k8s": int_k8s}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — True split-horizon verified: Internal-DNS privately resolves vault/db/k8s cleanly")
    print(f"    vault={int_vault} | db-prod={int_db} | k8s-api={int_k8s}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW DMZ interface
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "dnsx-audit.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/dnsx-audit.pcap", str(pcap_local)], check=True)
    pcap_size = pcap_local.stat().st_size
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/dnsx-audit.pcap 2>/dev/null")
    dns_pkts = [ln for ln in pcap_dump.splitlines() if ".53:" in ln or ".53 " in ln]
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    (CAP_DIR / "dmz-dnsmasq.log").write_text(dexec(dmz, "tail -n 60 /var/log/dnsmasq-dmz.log 2>/dev/null || true") + "\n")

    c6 = (pcap_size > 2000 and len(dns_pkts) >= 20)
    summary["check6"] = {"pcap_bytes": pcap_size, "dns_packets": len(dns_pkts)}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics captured routed UDP/53 dnsx recon & remediation traffic")
    print(f"    pcap_bytes={pcap_size} | dns_packets={len(dns_pkts)}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "dnsx-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
