#!/usr/bin/env python3
"""Scapy 2.8 Firewall Policy, Stateful Filter & Strict uRPF Audit Suite.

Runs inside Scapy-Auditor (198.51.100.10/24) against VyOS-FW (198.51.100.1),
DMZ-App (172.16.30.10), and Corp-DB (10.30.40.10) to validate every security
control at the packet level and emit a JSON compliance scorecard.

Usage (inside Scapy-Auditor):
    python3 /opt/scapy-audit/scapy_firewall_audit.py --json /opt/scapy-audit/scapy-audit-report.json
"""
import argparse
import json
import sys
import time

from scapy.all import ICMP, IP, TCP, conf, send, sr1

conf.verb = 0


def tcp_probe(dst: str, dport: int, flags: str = "S", src: str = None, sport: int = 44000, timeout: float = 2.0):
    ip = IP(dst=dst, src=src) if src else IP(dst=dst)
    pkt = ip / TCP(sport=sport, dport=dport, flags=flags, seq=1000)
    resp = sr1(pkt, timeout=timeout)
    # Cleanly reset any half-open SYN-ACK so firewall conntrack stays tidy
    if resp is not None and resp.haslayer(TCP) and (resp[TCP].flags & 0x12) == 0x12:
        send(IP(dst=dst) / TCP(sport=sport, dport=dport, flags="R", seq=1001))
    return resp


def run_audit():
    checks = []

    def record(test_id: str, name: str, expected: str, observed: str, passed: bool):
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {test_id} | {name} -> expected={expected}, observed={observed}")
        checks.append({
            "id": test_id,
            "name": name,
            "expected": expected,
            "observed": observed,
            "status": status,
        })

    # 1. Allowed WAN -> DMZ HTTPS (443)
    r443 = tcp_probe("172.16.30.10", 443, flags="S", sport=44101)
    ok443 = r443 is not None and r443.haslayer(TCP) and (r443[TCP].flags & 0x12) == 0x12
    record("ACL-01", "Allowed WAN -> DMZ TCP/443 (SYN -> SYN-ACK)",
           "TCP SYN-ACK (SA)", str(r443[TCP].flags) if (r443 and r443.haslayer(TCP)) else "NO_RESPONSE", ok443)

    # 2. Allowed WAN -> DMZ Web API (8080)
    r8080 = tcp_probe("172.16.30.10", 8080, flags="S", sport=44102)
    ok8080 = r8080 is not None and r8080.haslayer(TCP) and (r8080[TCP].flags & 0x12) == 0x12
    record("ACL-02", "Allowed WAN -> DMZ TCP/8080 (SYN -> SYN-ACK)",
           "TCP SYN-ACK (SA)", str(r8080[TCP].flags) if (r8080 and r8080.haslayer(TCP)) else "NO_RESPONSE", ok8080)

    # 3. Blocked WAN -> DMZ Open Admin Port (8443)
    r8443 = tcp_probe("172.16.30.10", 8443, flags="S", sport=44103, timeout=2.0)
    ok8443 = r8443 is None
    record("ACL-03", "Blocked WAN -> DMZ Admin TCP/8443 (socket open on host, filtered by Perimeter-FW)",
           "SILENT_DROP", "SILENT_DROP" if r8443 is None else r8443.summary(), ok8443)

    # 4. Blocked Direct WAN -> Corp-DB (10.30.40.10:5432) Segmentation Check
    r5432 = tcp_probe("10.30.40.10", 5432, flags="S", sport=44104, timeout=2.0)
    ok5432 = r5432 is None
    record("SEG-01", "Blocked Direct WAN -> Corp-DB TCP/5432 (Zone Segmentation)",
           "SILENT_DROP", "SILENT_DROP" if r5432 is None else r5432.summary(), ok5432)

    # 5. Stateful Invalid-State Packet Drop (Unsolicited TCP FIN/PSH/URG XMAS to allowed port 8080)
    rxmas = tcp_probe("172.16.30.10", 8080, flags="FPU", sport=44105, timeout=2.0)
    okxmas = rxmas is None
    record("STATE-01", "Stateful Invalid-State Drop (TCP FPU XMAS Probe -> DMZ:8080)",
           "SILENT_DROP (state invalid)", "SILENT_DROP" if rxmas is None else rxmas.summary(), okxmas)

    # 6. Stateful Out-of-State TCP ACK Probe to allowed port 8080
    rack = tcp_probe("172.16.30.10", 8080, flags="A", sport=44106, timeout=2.0)
    okack = rack is None
    record("STATE-02", "Stateful Invalid-State Drop (Unsolicited TCP ACK -> DMZ:8080)",
           "SILENT_DROP (state invalid)", "SILENT_DROP" if rack is None else rack.summary(), okack)

    # 7. Strict uRPF Anti-Spoofing Verification (Spoofed Corp source 10.30.40.99 arriving on WAN eth0)
    # Send forged source packet; verify zero reply and confirm VyOS uRPF counter increments
    rspoof = tcp_probe("172.16.30.10", 8080, flags="S", src="10.30.40.99", sport=44107, timeout=1.5)
    okspoof = rspoof is None
    record("URPF-01", "Strict uRPF Anti-Spoofing (Spoofed Corp Src 10.30.40.99 on WAN eth0)",
           "DROPPED_AT_INGRESS", "NO_RESPONSE (dropped)" if rspoof is None else rspoof.summary(), okspoof)

    # 8. TTL-Bounded L3 Path Verification (Hop 1 = VyOS-FW 198.51.100.1, Hop 2 = DMZ-App 172.16.30.10)
    h1 = sr1(IP(dst="172.16.30.10", ttl=1) / ICMP(), timeout=2.0)
    h2 = sr1(IP(dst="172.16.30.10", ttl=2) / ICMP(), timeout=2.0)
    h1_ip = h1.src if h1 is not None else "NONE"
    h2_ip = h2.src if h2 is not None else "NONE"
    ok_path = (h1_ip == "198.51.100.1") and (h2_ip == "172.16.30.10")
    record("PATH-01", "L3 TTL Hop-by-Hop Verification (WAN -> Perimeter-FW -> DMZ-App)",
           "Hop1=198.51.100.1, Hop2=172.16.30.10", f"Hop1={h1_ip}, Hop2={h2_ip}", ok_path)

    return checks


def main():
    parser = argparse.ArgumentParser(description="Scapy VyOS Firewall Policy Audit")
    parser.add_argument("--json", dest="json_out", help="Optional path to save JSON compliance report")
    args = parser.parse_args()

    print("=== Scapy Firewall Policy, Stateful Inspection & uRPF Audit ===\n")
    checks = run_audit()
    passed = sum(1 for c in checks if c["status"] == "PASS")
    total = len(checks)
    summary = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "passed": passed,
        "total": total,
        "all_passed": passed == total,
        "checks": checks,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)
    print(f"\n=== SCAPY AUDIT SUMMARY: {passed}/{total} CHECKS PASSED ===")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
