#!/usr/bin/env python3
"""Bounded in-topology UDP traffic generator for the GNS3 FastNetMon RTBH lab.

Safety guardrails (hardcoded):
  - ONLY allows targets inside RFC 5737 TEST-NET-2 lab subnet 198.51.100.0/24.
  - Mandatory duration cap of 30 seconds (default 15s); never runs indefinitely.
  - Stdlib-only Python 3 (runs cleanly on isolated GNS3 node client1).
"""

from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import signal
import socket
import sys
import time

ALLOWED_NETWORK = ipaddress.IPv4Network("198.51.100.0/24")
MAX_DURATION_SEC = 30.0
MIN_PAYLOAD_BYTES = 18
MAX_PAYLOAD_BYTES = 1472

_STOP_REQUESTED = False


def _handle_signal(_signum: int, _frame: object) -> None:
    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def validate_args(args: argparse.Namespace) -> ipaddress.IPv4Address:
    try:
        ip = ipaddress.IPv4Address(args.target)
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"Invalid IPv4 target {args.target!r}: {exc}") from exc

    if ip not in ALLOWED_NETWORK:
        raise ValueError(
            f"SAFETY GUARDRAIL REFUSED: target {ip} is outside lab-only RFC 5737 "
            f"subnet {ALLOWED_NETWORK}. Never target addresses outside this GNS3 topology."
        )

    if not (1 <= args.port <= 65535):
        raise ValueError(f"Port must be in 1..65535, got {args.port}")

    if not (0.5 <= args.duration <= MAX_DURATION_SEC):
        raise ValueError(
            f"SAFETY GUARDRAIL REFUSED: --duration must be between 0.5 and "
            f"{MAX_DURATION_SEC:.0f} seconds, got {args.duration}"
        )

    if not (MIN_PAYLOAD_BYTES <= args.payload_bytes <= MAX_PAYLOAD_BYTES):
        raise ValueError(
            f"--payload-bytes must be between {MIN_PAYLOAD_BYTES} and "
            f"{MAX_PAYLOAD_BYTES}, got {args.payload_bytes}"
        )

    if args.rate_pps < 0:
        raise ValueError(f"--rate-pps must be >= 0 (0 = unthrottled burst), got {args.rate_pps}")

    return ip


def run_flood(
    target_ip: str,
    port: int,
    duration: float,
    payload_bytes: int,
    rate_pps: float,
) -> dict[str, object]:
    # Fixed deterministic payload (non-empty ASCII pattern)
    pattern = b"GNS3-FNM-RTBH-LAB-TEST-"
    payload = (pattern * ((payload_bytes // len(pattern)) + 1))[:payload_bytes]

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dst = (target_ip, port)

    packets_sent = 0
    send_errors = 0

    start_utc = dt.datetime.now(dt.timezone.utc).isoformat()
    t0 = time.monotonic()
    deadline = t0 + duration

    # Amortize sleep calls in small batches so high PPS rates remain accurate
    batch_size = max(1, min(64, int(rate_pps // 50))) if rate_pps > 0 else 64

    try:
        while not _STOP_REQUESTED:
            now = time.monotonic()
            if now >= deadline:
                break

            for _ in range(batch_size):
                if _STOP_REQUESTED or time.monotonic() >= deadline:
                    break
                try:
                    sock.sendto(payload, dst)
                    packets_sent += 1
                except OSError:
                    # ICMP port unreachable or buffer pressure; keep going until deadline
                    send_errors += 1

            if rate_pps > 0 and packets_sent > 0:
                expected_elapsed = packets_sent / rate_pps
                actual_elapsed = time.monotonic() - t0
                sleep_for = expected_elapsed - actual_elapsed
                if sleep_for > 0.001:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(min(sleep_for, remaining))
    finally:
        sock.close()

    elapsed = max(time.monotonic() - t0, 1e-6)
    end_utc = dt.datetime.now(dt.timezone.utc).isoformat()

    payload_bytes_total = packets_sent * payload_bytes
    # L3 IPv4 (20B) + UDP (8B) header = 28B; L2 Ethernet (14B) + L3+L4 = 42B
    ip_bytes_total = packets_sent * (payload_bytes + 28)
    wire_bytes_total = packets_sent * (payload_bytes + 42)

    achieved_pps = packets_sent / elapsed
    payload_mbps = (payload_bytes_total * 8.0) / (elapsed * 1_000_000.0)
    ip_mbps = (ip_bytes_total * 8.0) / (elapsed * 1_000_000.0)
    wire_mbps = (wire_bytes_total * 8.0) / (elapsed * 1_000_000.0)

    return {
        "target": target_ip,
        "port": port,
        "allowed_network": str(ALLOWED_NETWORK),
        "start_utc": start_utc,
        "end_utc": end_utc,
        "configured_duration_sec": duration,
        "elapsed_sec": round(elapsed, 3),
        "payload_bytes": payload_bytes,
        "target_rate_pps": rate_pps,
        "packets_sent": packets_sent,
        "send_errors": send_errors,
        "payload_bytes_total": payload_bytes_total,
        "ip_bytes_total": ip_bytes_total,
        "achieved_pps": round(achieved_pps, 1),
        "payload_mbps": round(payload_mbps, 2),
        "ip_mbps": round(ip_mbps, 2),
        "wire_mbps": round(wire_mbps, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Bounded in-topology UDP traffic generator for GNS3 FastNetMon RTBH lab. "
            "Restricted to RFC 5737 198.51.100.0/24 and max 30s duration."
        )
    )
    parser.add_argument("--target", default="198.51.100.100", help="Target IPv4 in 198.51.100.0/24")
    parser.add_argument("--port", type=int, default=9999, help="Destination UDP port (default: 9999)")
    parser.add_argument(
        "--duration",
        type=float,
        default=15.0,
        help="Flood duration in seconds (0.5..30.0, default: 15.0)",
    )
    parser.add_argument(
        "--payload-bytes",
        type=int,
        default=1200,
        help="UDP payload size in bytes (18..1472, default: 1200)",
    )
    parser.add_argument(
        "--rate-pps",
        type=float,
        default=2000.0,
        help="Target packet rate in PPS (0 = unthrottled burst, default: 2000)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_out",
        help="Print JSON summary only",
    )
    args = parser.parse_args(argv)

    try:
        ip = validate_args(args)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    if not args.json_out:
        print(
            f"[udp_flood] Starting bounded lab-only UDP test -> {ip}:{args.port} "
            f"(duration={args.duration}s, payload={args.payload_bytes}B, "
            f"target_pps={args.rate_pps if args.rate_pps > 0 else 'burst'})",
            flush=True,
        )

    stats = run_flood(
        target_ip=str(ip),
        port=args.port,
        duration=args.duration,
        payload_bytes=args.payload_bytes,
        rate_pps=args.rate_pps,
    )

    if args.json_out:
        print(json.dumps(stats, indent=2))
    else:
        print(
            "[udp_flood] Completed:\n"
            f"  Target        : {stats['target']}:{stats['port']} (lab-only {stats['allowed_network']})\n"
            f"  Window (UTC)  : {stats['start_utc']} -> {stats['end_utc']}\n"
            f"  Elapsed       : {stats['elapsed_sec']} s\n"
            f"  Packets sent  : {stats['packets_sent']} (send_errors={stats['send_errors']})\n"
            f"  Bytes sent    : {stats['payload_bytes_total']} payload / {stats['ip_bytes_total']} IP\n"
            f"  Achieved rate : {stats['achieved_pps']} pps | {stats['ip_mbps']} Mbps (IP) / {stats['wire_mbps']} Mbps (wire)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
