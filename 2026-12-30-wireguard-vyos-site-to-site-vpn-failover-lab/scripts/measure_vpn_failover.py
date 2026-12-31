#!/usr/bin/env python3
"""
Deterministic 5 Hz (0.2s interval) WireGuard Dual-WAN Failover / Failback Timing Harness.
Runs continuous timestamped `ping -i 0.2 -D <target>` while triggering a real upstream
Cisco IOSv ISP-Primary GigabitEthernet0/0 shutdown (or no shutdown) at t=3.0s and
computes the exact contiguous packet-loss gap and outage duration in milliseconds!
"""
import argparse
import json
import re
import socket
import subprocess
import threading
import time
from pathlib import Path


def cisco_toggle(port: int, action: str):
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.settimeout(0.5)
    cmds = [
        "",
        "enable",
        "configure terminal",
        "interface GigabitEthernet0/0",
        "shutdown" if action == "cut" else "no shutdown",
        "end",
    ]
    for c in cmds:
        s.sendall((c + "\r\n").encode())
        time.sleep(0.35)
    time.sleep(0.5)
    s.close()


def main():
    ap = argparse.ArgumentParser(description="Measure WireGuard Dual-WAN Failover/Failback")
    ap.add_argument("--target", default="10.70.10.10")
    ap.add_argument("--isp-console-port", type=int, required=True)
    ap.add_argument("--branch-cid", default="", help="Optional Docker container ID for Branch-Host when running from GNS3 host")
    ap.add_argument("--action", choices=("cut", "restore"), required=True)
    ap.add_argument("--count", type=int, default=45)
    ap.add_argument("--trigger-after", type=float, default=2.6)
    ap.add_argument("--json-out", required=True)
    args = ap.parse_args()

    trigger_ts = {"t": None}

    def trigger_fn():
        time.sleep(args.trigger_after)
        trigger_ts["t"] = time.time()
        print(f"  >>> [EVENT] Cisco ISP-Primary Gi0/0 {'SHUTDOWN (silent upstream cut!)' if args.action == 'cut' else 'NO SHUTDOWN (primary restored!)'}", flush=True)
        cisco_toggle(args.isp_console_port, args.action)

    th = threading.Thread(target=trigger_fn, daemon=True)
    th.start()

    ping_cmd = ["ping", "-n", "-i", "0.2", "-D", "-c", str(args.count), "-W", "1", args.target]
    if args.branch_cid:
        ping_cmd = ["docker", "exec", args.branch_cid] + ping_cmd
    proc = subprocess.Popen(
        ping_cmd,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    replies = []
    for line in proc.stdout:
        m = re.search(r"\[(\d+\.\d+)\].*icmp_seq=(\d+).*time=([\d.]+)", line)
        if m:
            ts, seq, rtt = float(m.group(1)), int(m.group(2)), float(m.group(3))
            replies.append((seq, ts, rtt))
            if seq <= 4 or seq % 8 == 0 or (len(replies) >= 2 and seq - replies[-2][0] > 1):
                print(f"  seq={seq:02d} rtt={rtt:.2f} ms", flush=True)
    proc.wait()
    th.join(timeout=10)

    max_gap_pkts = 0
    max_gap_ms = 0.0
    gap_pair = [0, 0]
    for i in range(1, len(replies)):
        s_prev, t_prev, _ = replies[i - 1]
        s_curr, t_curr, _ = replies[i]
        lost = s_curr - s_prev - 1
        dt_ms = (t_curr - t_prev) * 1000.0
        if lost > max_gap_pkts or (lost == max_gap_pkts and dt_ms > max_gap_ms):
            max_gap_pkts = lost
            max_gap_ms = dt_ms
            gap_pair = [s_prev, s_curr]

    out = {
        "action": args.action,
        "target": args.target,
        "total_sent": args.count,
        "total_received": len(replies),
        "total_lost": args.count - len(replies),
        "contiguous_lost_pings": max_gap_pkts,
        "gap_between_seq": gap_pair,
        "measured_outage_ms": round(max_gap_ms, 1) if max_gap_pkts > 0 else 0.0,
        "measured_outage_sec": round(max_gap_ms / 1000.0, 2) if max_gap_pkts > 0 else 0.0,
        "avg_rtt_ms": round(sum(r[2] for r in replies) / max(len(replies), 1), 2),
    }
    Path(args.json_out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2), flush=True)


if __name__ == "__main__":
    main()
