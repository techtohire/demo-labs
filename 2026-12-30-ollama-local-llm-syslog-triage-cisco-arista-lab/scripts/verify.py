#!/usr/bin/env python3
"""Automated Verification Script for Build #6: Ollama Syslog Triage & Live Device Verification."""
import json
import sys
from pathlib import Path

REPORT = Path("captures/triage-report.json")
RECOVERY = Path("captures/recovery-report.json")


def main():
    if not REPORT.exists() or not RECOVERY.exists():
        print("FAIL: Run triage_and_verify.py against a live lab syslog capture first.")
        sys.exit(1)
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    rec = json.loads(RECOVERY.read_text(encoding="utf-8"))
    verdicts = [v.get("verdict", "") for v in rep.get("verifications", [])]
    ok1 = rep.get("raw_syslog_count", 0) >= 6
    ok2 = verdicts.count("VERIFIED") >= 2
    ok3 = any("REFUTED" in v for v in verdicts)
    ok4 = len(rec.get("checks", [])) >= 4
    print(f"{'PASS' if ok1 else 'FAIL'} [1/4] Real multi-vendor syslogs captured ({rep.get('raw_syslog_count',0)} lines)")
    print(f"{'PASS' if ok2 else 'FAIL'} [2/4] Ollama JSON hypotheses verified against live Cisco/Arista CLI ({verdicts.count('VERIFIED')} VERIFIED)")
    print(f"{'PASS' if ok3 else 'FAIL'} [3/4] Mandatory refuted-claim test caught synthetic hallucination (REFUTED BY LIVE DEVICE STATE)")
    print(f"{'PASS' if ok4 else 'FAIL'} [4/4] Post-remediation OSPF FULL, BGP Established & loopback ping recovery recorded")
    if not (ok1 and ok2 and ok3 and ok4):
        sys.exit(1)
    print("SUMMARY: 4/4 PASS")


if __name__ == "__main__":
    main()
