#!/usr/bin/env python3
"""Measure exact EVPN-VXLAN failover convergence during a TRUE silent spine failure.

Sends continuous 10 Hz ICMP probes (0.1s interval) from tenant-host-a -> tenant-host-b,
injects a silent iptables-nft blackhole on <active_spine>:eth1 (carrier stays UP on leaf-1!),
and records exact lost sequence count & exact wall-clock outage duration in milliseconds.
"""
import argparse
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path


def run(cmd, check=True):
    return subprocess.run(cmd, shell=True, text=True, capture_output=True, check=check)


def inject_silent_failure(spine_ctr: str, delay_s: float):
    time.sleep(delay_s)
    print(f"\n>>> [t={delay_s:.1f}s] INJECTING TRUE SILENT FAILURE on {spine_ctr}:eth1 (iptables-nft DROP — carrier stays UP!) <<<", flush=True)
    for chain, flag in [("INPUT", "-i eth1"), ("FORWARD", "-i eth1"), ("OUTPUT", "-o eth1")]:
        run(f"docker exec {spine_ctr} iptables-nft -I {chain} {flag} -j DROP")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["no-bfd", "with-bfd"])
    ap.add_argument("--spine", required=True, help="Active spine container name, e.g. clab-ag-evpn-vxlan-clos-spine-1")
    ap.add_argument("--host-a", default="clab-ag-evpn-vxlan-clos-tenant-host-a")
    ap.add_argument("--target", default="10.100.10.12")
    ap.add_argument("--duration", type=float, default=16.0)
    ap.add_argument("--inject-at", type=float, default=2.0)
    ap.add_argument("--json-out", required=True)
    args = ap.parse_args()

    # Clear any old rules first just in case
    run(f"docker exec {args.spine} iptables-nft -F", check=False)

    t_inj = threading.Thread(target=inject_silent_failure, args=(args.spine, args.inject_at), daemon=True)
    t_inj.start()

    count = int(args.duration * 10)
    # Use BusyBox/iputils ping with 0.1s interval via Python loop or ping -i 0.1
    t0 = time.monotonic()
    # Run single-shot sub-second probes via ping -i 0.1 -W 1 -c <count>
    proc = subprocess.Popen(
        ["docker", "exec", args.host_a, "ping", "-i", "0.1", "-W", "1", "-c", str(count), args.target],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    replies = []  # list of (seq, elapsed_ms)
    for line in proc.stdout:
        m = re.search(r"seq=(\d+).*time=([\d.]+)\s*ms", line)
        if m:
            seq = int(m.group(1))
            el_ms = (time.monotonic() - t0) * 1000.0
            replies.append((seq, el_ms))
            if seq % 10 == 0 or (len(replies) >= 2 and replies[-1][0] - replies[-2][0] > 1):
                print(f"  reply seq={seq:3d}  t={el_ms:7.1f} ms  rtt={m.group(2)} ms", flush=True)
    proc.wait()
    t_inj.join(timeout=2)

    # Analyze largest contiguous gap in received seq numbers (the failover outage window!)
    max_seq_gap = 0
    gap_start_seq = gap_end_seq = 0
    outage_ms = 0.0
    for i in range(1, len(replies)):
        prev_seq, prev_ms = replies[i - 1]
        cur_seq, cur_ms = replies[i]
        missed = cur_seq - prev_seq - 1
        if missed > max_seq_gap:
            max_seq_gap = missed
            gap_start_seq = prev_seq
            gap_end_seq = cur_seq
            outage_ms = round(cur_ms - prev_ms, 1)

    total_sent = count
    total_rx = len(replies)
    total_lost = max(0, total_sent - total_rx)

    res = {
        "mode": args.mode,
        "active_spine": args.spine,
        "total_sent": total_sent,
        "total_received": total_rx,
        "total_lost": total_lost,
        "contiguous_lost_pings": max_seq_gap,
        "gap_between_seq": [gap_start_seq, gap_end_seq],
        "measured_outage_ms": outage_ms,
        "measured_outage_sec": round(outage_ms / 1000.0, 2),
    }
    Path(args.json_out).write_text(json.dumps(res, indent=2) + "\n")
    print("\n" + ("=" * 64))
    print(f"MEASURED RESULT ({args.mode}):")
    print(f"  Contiguous lost pings : {max_seq_gap} (between seq={gap_start_seq} and seq={gap_end_seq})")
    print(f"  Measured outage window: {outage_ms:.1f} ms ({outage_ms/1000.0:.2f} seconds)")
    print(f"  Total sent / received : {total_sent} / {total_rx} (lost {total_lost})")
    print("=" * 64, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
