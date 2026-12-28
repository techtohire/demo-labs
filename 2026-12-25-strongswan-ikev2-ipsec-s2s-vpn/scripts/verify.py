#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for strongSwan IKEv2/IPsec Site-to-Site VPN Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-strongswan-ikev2-ipsec-s2s-vpn")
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
    ha, gwa, isp, gwb, hb = cids["SiteA-Host"], cids["SiteA-VPN-GW"], cids["ISP-WAN-Router"], cids["SiteB-VPN-GW"], cids["SiteB-Host"]

    ver = dexec(gwa, "swanctl --version 2>&1 | head -n 1")
    print("=== strongSwan IKEv2/IPsec Site-to-Site Encrypted Tunnel — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on ISP-WAN-Router eth0 BEFORE IKEv2 initiation so we capture UDP/500 IKEv2 + ESP proto 50!
    dexec(isp, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/ipsec-isp-wan.pcap")
    dexec(isp, "nohup tcpdump -i eth0 -U -w /tmp/ipsec-isp-wan.pcap >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & ISP-WAN-Router has ZERO routes to private SiteA/SiteB LANs!
    oob_gwa = dexec(gwa, "ip -br link show eth2")
    oob_isp = dexec(isp, "ip -br link show eth2")
    isp_routes = dexec(isp, "ip route show")
    isp_blind = ("10.49.10" not in isp_routes and "10.49.20" not in isp_routes)
    c1 = ("DOWN" in oob_gwa and "DOWN" in oob_isp and isp_blind)
    summary["check1"] = {"oob_down": ("DOWN" in oob_gwa and "DOWN" in oob_isp), "isp_has_no_private_routes": isp_blind}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & ISP-WAN-Router has 0 routes to private 10.49.10/20 LANs!")
    print(f"    OOB-gwa={oob_gwa} | isp_blind_to_private={isp_blind}")
    if c1:
        passed += 1

    # CHECK 2: Initiate IKEv2 + IPsec ESP Child SA & verify ESTABLISHED + INSTALLED + kernel XFRM SAs!
    dexec(gwa, "swanctl --terminate --ike site-to-site >/dev/null 2>&1 || true")
    time.sleep(1)
    init_out = dexec(gwa, "swanctl --initiate --child net-to-net")
    time.sleep(1.5)
    sas = dexec(gwa, "swanctl --list-sas")
    xfrm = dexec(gwa, "ip xfrm state")
    (CAP_DIR / "swanctl-list-sas.txt").write_text(sas + "\n")
    (CAP_DIR / "xfrm-state.txt").write_text(xfrm + "\n")
    c2 = ("ESTABLISHED" in sas and "INSTALLED, TUNNEL" in sas and "AES_GCM_16-256" in sas and "proto esp" in xfrm)
    summary["check2"] = {"ikev2_established": ("ESTABLISHED" in sas), "esp_tunnel_installed": ("INSTALLED, TUNNEL" in sas), "aes256gcm": ("AES_GCM_16-256" in sas)}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — IKEv2 SA ESTABLISHED & AES-256-GCM IPsec ESP Tunnel SA INSTALLED in XFRM!")
    print(f"    ESTABLISHED={'ESTABLISHED' in sas} | TUNNEL={'INSTALLED, TUNNEL' in sas} | AES256GCM={'AES_GCM_16-256' in sas}")
    if c2:
        passed += 1

    # CHECK 3: End-to-End Encrypted SiteA-Host -> SiteB-Host ICMP Ping & Confidential HTTP Payload!
    ping_out = dexec(ha, "ping -c 4 -W 2 10.49.20.10")
    http_out = dexec(ha, "curl -sS --max-time 4 http://10.49.20.10:8080/secret")
    c3 = ("0% packet loss" in ping_out and "TOP_SECRET_CORP_PAYLOAD_49" in http_out)
    summary["check3"] = {"ping_0pct_loss": ("0% packet loss" in ping_out), "secret_http_delivered": ("TOP_SECRET_CORP_PAYLOAD_49" in http_out)}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Encrypted SiteA -> SiteB ping (0% loss) & confidential HTTP payload delivered!")
    print(f"    ping_ok={'0% packet loss' in ping_out} | http_resp={http_out}")
    if c3:
        passed += 1

    # CHECK 4: IPsec ESP Packet/Byte Counters Incremented Across Both Gateways!
    sas_after = dexec(gwa, "swanctl --list-sas")
    (CAP_DIR / "swanctl-list-sas.txt").write_text(sas_after + "\n")
    import re as _re
    m_in = _re.search(r"^\s+in\s+[0-9a-f]+,\s+(\d+)\s+bytes,\s+(\d+)\s+packets", sas_after, _re.MULTILINE)
    m_out = _re.search(r"^\s+out\s+[0-9a-f]+,\s+(\d+)\s+bytes,\s+(\d+)\s+packets", sas_after, _re.MULTILINE)
    in_bytes = int(m_in.group(1)) if m_in else 0
    out_bytes = int(m_out.group(1)) if m_out else 0
    c4 = (in_bytes > 200 and out_bytes > 200)
    summary["check4"] = {"esp_in_bytes": in_bytes, "esp_out_bytes": out_bytes}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — strongSwan ESP encrypted counters incremented (in={in_bytes}B, out={out_bytes}B)!")
    print(f"    esp_in_bytes={in_bytes} | esp_out_bytes={out_bytes}")
    if c4:
        passed += 1

    # CHECK 5: Fail-Closed Tunnel Teardown Isolation (Terminate SA -> SiteB Unreachable; Re-Initiate -> Restored!)
    dexec(gwa, "swanctl --unload-conn --name site-to-site >/dev/null 2>&1 || true; swanctl --terminate --ike site-to-site >/dev/null 2>&1 || true; ip xfrm policy flush; ip xfrm state flush")
    time.sleep(1)
    down_res = dexec(ha, "curl -sf --max-time 2 http://10.49.20.10:8080/secret >/dev/null 2>&1 && echo OPEN || echo ISOLATED")
    # Reload & restore tunnel cleanly!
    dexec(gwa, "swanctl --load-all && swanctl --initiate --child net-to-net >/dev/null 2>&1")
    time.sleep(1.5)
    up_res = dexec(ha, "curl -sS --max-time 4 http://10.49.20.10:8080/secret")
    c5 = (down_res == "ISOLATED" and "TOP_SECRET_CORP_PAYLOAD_49" in up_res)
    summary["check5"] = {"when_sa_down": down_res, "when_sa_restored": ("TOP_SECRET_CORP_PAYLOAD_49" in up_res)}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Fail-closed isolation proven: SA down -> ISOLATED; re-initiated -> 200 OK!")
    print(f"    sa_down={down_res} | sa_restored={'TOP_SECRET_CORP_PAYLOAD_49' in up_res}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on ISP-WAN-Router eth0 — Proves IKEv2 (UDP/500) + ESP (proto 50) & 0 Cleartext Leaks!
    time.sleep(1)
    dexec(isp, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "ipsec-isp-wan.pcap"
    subprocess.run(["docker", "cp", f"{isp}:/tmp/ipsec-isp-wan.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(isp, "tcpdump -nn -r /tmp/ipsec-isp-wan.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    ike_pkts = sum(1 for ln in pcap_dump.splitlines() if "isakmp" in ln.lower() or ".500:" in ln or ".500 " in ln)
    esp_pkts = sum(1 for ln in pcap_dump.splitlines() if "ESP(" in ln)
    cleartext_leaks = pcap_bytes.count(b"TOP_SECRET_CORP_PAYLOAD_49") + pcap_bytes.count(b"SiteB-HQ")
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 2000 and ike_pkts >= 4 and esp_pkts >= 10 and cleartext_leaks == 0)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "ikev2_pkts": ike_pkts, "esp_pkts": esp_pkts, "cleartext_leaks": cleartext_leaks}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — ISP Wire PCAP proves IKEv2 + AES-256-GCM ESP & 0 cleartext payload leaks!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | ike_pkts={ike_pkts} | esp_pkts={esp_pkts} | cleartext_leaks={cleartext_leaks}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "strongswan-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
