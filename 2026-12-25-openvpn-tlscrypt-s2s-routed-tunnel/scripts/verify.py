#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for OpenVPN TLS-Crypt Site-to-Site VPN Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-openvpn-tlscrypt-s2s-routed-tunnel")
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
    hq_gw = cids["HQ-OpenVPN-GW"]
    isp = cids["ISP-WAN-Router"]
    br_gw = cids["Branch-OpenVPN-GW"]
    br_cli = cids["Branch-Client"]

    ver = dexec(hq_gw, "openvpn --version 2>&1 | head -n 1")
    print("=== OpenVPN TLS-Crypt Site-to-Site Routed VPN Across Blind ISP — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Ensure OpenVPN daemons are running cleanly before starting PCAP
    if not dexec(br_gw, "pidof openvpn"):
        dexec(br_gw, "openvpn --config /etc/openvpn/client.conf --daemon")
        time.sleep(3)

    # Start live wire PCAP on Blind ISP-WAN-Router eth0 (captures encrypted UDP/1194 & proves ZERO cleartext leaks!)
    dexec(isp, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/isp-openvpn.pcap")
    dexec(isp, "nohup tcpdump -i eth0 -U -w /tmp/isp-openvpn.pcap 'udp port 1194 or host 198.51.100.10' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & ISP-WAN-Router is 100% BLIND (zero 10.55.x private routes!)
    oob_hq = dexec(hq_gw, "ip -br link show eth2")
    oob_br = dexec(br_gw, "ip -br link show eth2")
    isp_rt = dexec(isp, "ip route show")
    isp_blind = ("10.55." not in isp_rt and "10.254." not in isp_rt)
    c1 = ("DOWN" in oob_hq and "DOWN" in oob_br and isp_blind)
    summary["check1"] = {"oob_down": ("DOWN" in oob_hq and "DOWN" in oob_br), "isp_blind_zero_private_routes": isp_blind}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & ISP-WAN-Router has ZERO private 10.55.0.0/16 routes!")
    print(f"    OOB-hq={oob_hq} | isp_blind={isp_blind}")
    if c1:
        passed += 1

    # CHECK 2: OpenVPN TLS-Crypt + AES-256-GCM Tunnel UP with iroute 10.55.20.0/24 & tun0 on both gateways!
    hq_tun = dexec(hq_gw, "ip -4 -o addr show tun0")
    br_tun = dexec(br_gw, "ip -4 -o addr show tun0")
    cli_log = dexec(br_gw, "cat /var/log/openvpn/client.log")
    srv_status = dexec(hq_gw, "cat /var/log/openvpn/status.log")
    (CAP_DIR / "openvpn-status.log").write_text(srv_status + "\n")
    (CAP_DIR / "openvpn-client.log").write_text(cli_log + "\n")
    cipher_ok = ("AES-256-GCM" in cli_log and "Initialization Sequence Completed" in cli_log)
    c2 = ("10.254.55.1" in hq_tun and "10.254.55." in br_tun and "branch-gw" in srv_status and cipher_ok)
    summary["check2"] = {"hq_tun0": hq_tun, "br_tun0": br_tun, "aes_256_gcm_negotiated": cipher_ok}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — OpenVPN TLS-Crypt + AES-256-GCM tunnel UP on both gateways!")
    print(f"    cipher_aes256gcm={cipher_ok} | branch_gw_in_status={'branch-gw' in srv_status}")
    if c2:
        passed += 1

    # CHECK 3: End-to-end encrypted Branch-Client (10.55.20.10) -> HQ-App-Host (10.55.10.10) ping + confidential HTTP API!
    ping_out = dexec(br_cli, "ping -c 3 -W 2 10.55.10.10")
    api_out = dexec(br_cli, "curl -sS --max-time 4 http://10.55.10.10:8080/vault/secret")
    (CAP_DIR / "hq-api-response.json").write_text(api_out + "\n")
    c3 = (" 0% packet loss" in ping_out and "SECRET_OPENVPN_PAYLOAD_54" in api_out)
    summary["check3"] = {"ping_0_loss": (" 0% packet loss" in ping_out), "secret_api_delivered": ("SECRET_OPENVPN_PAYLOAD_54" in api_out)}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Encrypted Branch -> HQ ping (0% loss) & SECRET_OPENVPN_PAYLOAD_54 delivered!")
    print(f"    ping_ok={' 0% packet loss' in ping_out} | api_payload={'SECRET_OPENVPN_PAYLOAD_54' in api_out}")
    if c3:
        passed += 1

    # CHECK 4: OpenVPN Status Counters show encrypted bytes received/sent for branch-gw!
    time.sleep(1.5)
    srv_status2 = dexec(hq_gw, "cat /var/log/openvpn/status.log")
    (CAP_DIR / "openvpn-status.log").write_text(srv_status2 + "\n")
    br_line = next((ln for ln in srv_status2.splitlines() if ln.startswith("branch-gw,")), "")
    parts = br_line.split(",") if br_line else []
    rx_b = int(parts[2]) if len(parts) > 3 and parts[2].isdigit() else 0
    tx_b = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
    c4 = (rx_b > 1000 and tx_b > 1000)
    summary["check4"] = {"branch_gw_rx_bytes": rx_b, "branch_gw_tx_bytes": tx_b}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — OpenVPN status counters verified encrypted tunnel traffic (rx={rx_b}B, tx={tx_b}B)!")
    if c4:
        passed += 1

    # CHECK 5: Fail-Closed Resilience — Stopping OpenVPN immediately isolates Branch -> HQ; restarting restores HTTP 200!
    dexec(br_gw, "kill $(pidof openvpn) 2>/dev/null || true")
    time.sleep(1.5)
    iso = dexec(br_cli, "curl -sf --max-time 2 http://10.55.10.10:8080/vault/secret >/dev/null 2>&1 && echo LEAK || echo ISOLATED")
    dexec(br_gw, "openvpn --config /etc/openvpn/client.conf --daemon")
    for _ in range(25):
        if "10.254.55." in dexec(br_gw, "ip -4 addr show tun0 2>/dev/null || true"):
            break
        time.sleep(0.5)
    time.sleep(1.0)
    restored = dexec(br_cli, "curl -sS --max-time 4 -o /dev/null -w '%{http_code}' http://10.55.10.10:8080/vault/secret")
    c5 = (iso == "ISOLATED" and restored == "200")
    summary["check5"] = {"tunnel_down_state": iso, "tunnel_restored_http": restored}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Fail-closed teardown isolated Branch ({iso}) & reconnect restored HTTP {restored}!")
    if c5:
        passed += 1

    # CHECK 6: Blind ISP Wire PCAP Forensics — Encrypted UDP/1194 frames ONLY & ZERO cleartext payload leaks!
    time.sleep(1)
    dexec(isp, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "isp-openvpn.pcap"
    subprocess.run(["docker", "cp", f"{isp}:/tmp/isp-openvpn.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    cleartext_leak = (b"SECRET_OPENVPN_PAYLOAD_54" in pcap_bytes)
    pcap_dump = dexec(isp, "tcpdump -nn -r /tmp/isp-openvpn.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    udp1194 = sum(1 for ln in lines if ".1194" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 4000 and udp1194 >= 20 and not cleartext_leak)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "udp_1194_pkts": udp1194, "cleartext_leak": cleartext_leak}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Blind ISP PCAP shows {udp1194} encrypted UDP/1194 pkts & ZERO cleartext leaks!")
    print(f"    pcap_bytes={len(pcap_bytes)} | udp_1194={udp1194} | cleartext_leak={cleartext_leak}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "openvpn-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
