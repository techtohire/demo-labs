#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for PowerDNS REST API Zone Automation & AXFR ACL Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-powerdns-rest-api-zone-automation")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
API_KEY = "LabPDNSApiKey50Secret"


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
    ctrl, fw, pdns, cli = cids["NetAuto-Controller"], cids["Edge-FRR-FW"], cids["Auth-PowerDNS"], cids["Client-Resolver"]

    ver = dexec(pdns, "pdns_server --version 2>&1 | head -n 1")
    print("=== PowerDNS Authoritative REST API Zone Automation & AXFR ACL — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (Auth-PowerDNS link: TCP/8081 API + UDP/TCP 53 DNS!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/pdns-automation.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/pdns-automation.pcap 'port 8081 or port 53' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & Untrusted Client-Resolver -> PowerDNS (:8081) REST API DROPPED!
    oob_ctrl = dexec(ctrl, "ip -br link show eth1")
    oob_pdns = dexec(pdns, "ip -br link show eth1")
    cli_api = dexec(cli, f"curl -sf --max-time 2 -H 'X-API-Key: {API_KEY}' http://172.16.50.10:8081/api/v1/servers/localhost >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_8081 = any("8081" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_ctrl and "DOWN" in oob_pdns and cli_api == "BLOCKED" and drop_8081)
    summary["check1"] = {"oob_down": ("DOWN" in oob_ctrl and "DOWN" in oob_pdns), "client_8081_api": cli_api, "fw_drop_8081": drop_8081}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops untrusted Client -> PowerDNS (:8081) API!")
    print(f"    OOB-pdns={oob_pdns} | client_api={cli_api} | fw_drop_8081={drop_8081}")
    if c1:
        passed += 1

    # CHECK 2: NetAuto-Controller provisions zone corp.lab. & RRsets via PowerDNS REST API (:8081)!
    dexec(ctrl, f"curl -sS -X DELETE -H 'X-API-Key: {API_KEY}' http://172.16.50.10:8081/api/v1/servers/localhost/zones/corp.lab. >/dev/null 2>&1 || true")
    zone_payload = json.dumps({
        "name": "corp.lab.",
        "kind": "Native",
        "nameservers": ["ns1.corp.lab."],
        "rrsets": [
            {"name": "ns1.corp.lab.", "type": "A", "ttl": 300, "records": [{"content": "172.16.50.10", "disabled": False}]},
            {"name": "api.corp.lab.", "type": "A", "ttl": 60, "records": [{"content": "172.16.50.100", "disabled": False}]},
            {"name": "db.corp.lab.", "type": "A", "ttl": 300, "records": [{"content": "10.50.20.50", "disabled": False}]},
            {"name": "corp.lab.", "type": "TXT", "ttl": 300, "records": [{"content": "\"v=spf1 ip4:172.16.50.0/24 -all\"", "disabled": False}]},
        ],
    })
    create_code = dexec(
        ctrl,
        f"curl -sS -o /tmp/zone_create.json -w '%{{http_code}}' -X POST -H 'X-API-Key: {API_KEY}' "
        f"-H 'Content-Type: application/json' -d '{zone_payload}' http://172.16.50.10:8081/api/v1/servers/localhost/zones",
    )
    zone_json = dexec(ctrl, f"curl -sS -H 'X-API-Key: {API_KEY}' http://172.16.50.10:8081/api/v1/servers/localhost/zones/corp.lab.")
    (CAP_DIR / "pdns-zone-phase1.json").write_text(zone_json + "\n")
    c2 = (create_code == "201" and "172.16.50.100" in zone_json and "v=spf1" in zone_json)
    summary["check2"] = {"zone_create_http": create_code, "api_ip_seeded": ("172.16.50.100" in zone_json)}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — NetAuto-Controller created corp.lab. zone & RRsets via REST API (HTTP 201)!")
    print(f"    create_http={create_code} | seeded_records=api(172.16.50.100), db(10.50.20.50), TXT(SPF)")
    if c2:
        passed += 1

    # CHECK 3: Client-Resolver resolves A & TXT records live over UDP/53 across Edge-FRR-FW!
    ans_api = dexec(cli, "dig @172.16.50.10 api.corp.lab A +short")
    ans_db = dexec(cli, "dig @172.16.50.10 db.corp.lab A +short")
    ans_txt = dexec(cli, "dig @172.16.50.10 corp.lab TXT +short")
    c3 = (ans_api == "172.16.50.100" and ans_db == "10.50.20.50" and "v=spf1 ip4:172.16.50.0/24 -all" in ans_txt)
    summary["check3"] = {"api_a": ans_api, "db_a": ans_db, "spf_txt": ans_txt}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Client-Resolver verified live UDP/53 A & TXT DNS resolution!")
    print(f"    api.corp.lab={ans_api} | db.corp.lab={ans_db} | TXT={ans_txt}")
    if c3:
        passed += 1

    # CHECK 4: Automated Live Blue/Green Cutover via REST API PATCH (api.corp.lab .100 -> .200 + canary .201)!
    patch_payload = json.dumps({
        "rrsets": [
            {"name": "api.corp.lab.", "type": "A", "ttl": 60, "changetype": "REPLACE", "records": [{"content": "172.16.50.200", "disabled": False}]},
            {"name": "canary.corp.lab.", "type": "A", "ttl": 60, "changetype": "REPLACE", "records": [{"content": "172.16.50.201", "disabled": False}]},
        ]
    })
    patch_code = dexec(
        ctrl,
        f"curl -sS -o /dev/null -w '%{{http_code}}' -X PATCH -H 'X-API-Key: {API_KEY}' "
        f"-H 'Content-Type: application/json' -d '{patch_payload}' http://172.16.50.10:8081/api/v1/servers/localhost/zones/corp.lab.",
    )
    ans_api_new = dexec(cli, "dig @172.16.50.10 api.corp.lab A +short")
    ans_canary = dexec(cli, "dig @172.16.50.10 canary.corp.lab A +short")
    c4 = (patch_code == "204" and ans_api_new == "172.16.50.200" and ans_canary == "172.16.50.201")
    summary["check4"] = {"patch_http": patch_code, "api_cutover_ip": ans_api_new, "canary_ip": ans_canary}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Automated REST API PATCH shifted api.corp.lab .100 -> .200 & added canary .201!")
    print(f"    patch_http={patch_code} | api_new={ans_api_new} | canary={ans_canary}")
    if c4:
        passed += 1

    # CHECK 5: AXFR Zone Transfer ACL Proof (Untrusted Client REFUSED; Authorized NetAuto-Controller SUCCEEDS!)
    axfr_cli = dexec(cli, "dig @172.16.50.10 corp.lab AXFR +time=2")
    axfr_ctrl = dexec(ctrl, "dig @172.16.50.10 corp.lab AXFR +time=2")
    (CAP_DIR / "axfr-audit.txt").write_text("=== CLIENT (BLOCKED) ===\n" + axfr_cli + "\n\n=== NETAUTO (ALLOWED) ===\n" + axfr_ctrl + "\n")
    cli_blocked = ("Transfer failed" in axfr_cli or "REFUSED" in axfr_cli) and ("172.16.50.201" not in axfr_cli)
    ctrl_ok = ("172.16.50.200" in axfr_ctrl and "172.16.50.201" in axfr_ctrl and "10.50.20.50" in axfr_ctrl)
    c5 = (cli_blocked and ctrl_ok)
    summary["check5"] = {"client_axfr_blocked": cli_blocked, "controller_axfr_allowed": ctrl_ok}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — AXFR ACL enforced: untrusted Client REFUSED; authorized NetAuto-Controller SUCCEEDED!")
    print(f"    client_axfr_blocked={cli_blocked} | controller_axfr_ok={ctrl_ok}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (TCP/8081 REST API + UDP/TCP 53 DNS/AXFR!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "pdns-automation.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/pdns-automation.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/pdns-automation.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    p8081 = sum(1 for ln in pcap_dump.splitlines() if ".8081:" in ln or ".8081 " in ln)
    p53 = sum(1 for ln in pcap_dump.splitlines() if ".53:" in ln or ".53 " in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 5000 and p8081 >= 20 and p53 >= 15)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "api_8081_pkts": p8081, "dns_53_pkts": p53}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures PowerDNS REST API (:8081) & DNS/AXFR (:53) flows!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | api_8081={p8081} | dns_53={p53}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "pdns-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
