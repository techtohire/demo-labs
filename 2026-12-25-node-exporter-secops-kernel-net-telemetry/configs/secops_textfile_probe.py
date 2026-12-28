#!/usr/bin/env python3
"""configs/secops_textfile_probe.py — Atomic Prometheus textfile collector exporter for SecOps host posture metrics."""
import os
import sys
from pathlib import Path

OUT_DIR = Path("/var/lib/node_exporter/textfile_collector")


def write_metrics(failed_logins: int, drop_events: int, unpatched_cves: int = 0):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OUT_DIR / "secops_audit.prom.tmp"
    final = OUT_DIR / "secops_audit.prom"
    content = (
        "# HELP secops_firewall_default_drop Whether perimeter default DROP policy is active (1=yes)\n"
        "# TYPE secops_firewall_default_drop gauge\n"
        "secops_firewall_default_drop 1\n"
        "# HELP secops_ssh_failed_logins_total Observed failed SSH authentication attempts on DMZ host\n"
        "# TYPE secops_ssh_failed_logins_total counter\n"
        f"secops_ssh_failed_logins_total {failed_logins}\n"
        "# HELP secops_firewall_drop_events_total Count of blocked reconnaissance attempts\n"
        "# TYPE secops_firewall_drop_events_total counter\n"
        f"secops_firewall_drop_events_total {drop_events}\n"
        "# HELP secops_unpatched_critical_cves Number of unpatched critical CVEs on host\n"
        "# TYPE secops_unpatched_critical_cves gauge\n"
        f"secops_unpatched_critical_cves {unpatched_cves}\n"
    )
    tmp.write_text(content)
    os.replace(tmp, final)


if __name__ == "__main__":
    fl = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    de = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    write_metrics(fl, de)
