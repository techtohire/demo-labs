#!/usr/bin/env python3
"""
Benign, lab-only simulated C2 HTTP check-in generator for `wkstn1` (10.20.0.10).

SAFETY GUARD: Only communicates with RFC 5737 TEST-NET-2 (198.51.100.0/24)
inside the isolated GNS3 lab. Never sends traffic to the public internet and
contains no malware functionality.

Characteristics (designed for Zeek + RITA v5 beacon scoring & LLM triage):
  - Destination: http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=wkstn1&seq=<n>
  - Interval: 15.0s +/- 1.0s small jitter
  - User-Agent: SyncAgent/0.1
  - Connection: close (distinct TCP connection per check-in so Zeek/RITA score
    inter-arrival timing and firewall blocks register immediately as S0)
  - Timeout: 3.0s so blocked check-ins fail cleanly and log S0 in Zeek conn.log
"""

import argparse
import http.client
import ipaddress
import random
import signal
import socket
import sys
import time
from datetime import datetime, timezone

LAB_ALLOWED_NET = ipaddress.ip_network("198.51.100.0/24")
RUNNING = True


def _handle_stop(signum, _frame):
    global RUNNING
    RUNNING = False
    print(f"[{utc_now()}] Received signal {signum}, stopping beacon generator.", flush=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_lab_host(hostname: str, port: int) -> str:
    infos = socket.getaddrinfo(hostname, port, socket.AF_INET, socket.SOCK_STREAM)
    if not infos:
        raise OSError(f"No IPv4 address returned for {hostname}")
    ip_str = infos[0][4][0]
    if ipaddress.ip_address(ip_str) not in LAB_ALLOWED_NET:
        raise ValueError(
            f"Refusing to connect to {ip_str}: outside lab RFC 5737 range {LAB_ALLOWED_NET}"
        )
    return ip_str


def send_checkin(hostname: str, port: int, host_tag: str, seq: int, timeout: float) -> None:
    t0 = time.monotonic()
    path = f"/api/v1/checkin?host={host_tag}&seq={seq}"
    try:
        resolved_ip = resolve_lab_host(hostname, port)
        conn = http.client.HTTPConnection(resolved_ip, port=port, timeout=timeout)
        try:
            headers = {
                "Host": f"{hostname}:{port}",
                "User-Agent": "SyncAgent/0.1",
                "Accept": "application/json",
                "Connection": "close",
            }
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            body = resp.read(256)
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            print(
                f"[{utc_now()}] seq={seq} dst={resolved_ip}:{port} status={resp.status} "
                f"bytes={len(body)} elapsed_ms={elapsed_ms:.1f}",
                flush=True,
            )
        finally:
            conn.close()
    except Exception as exc:
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        print(
            f"[{utc_now()}] seq={seq} dst={hostname}:{port} ERROR={type(exc).__name__}: {exc} "
            f"elapsed_ms={elapsed_ms:.1f}",
            flush=True,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Lab-only simulated HTTP beacon generator.")
    parser.add_argument("--host", default="cdn-sync.telemetry-lab.example")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--tag", default="wkstn1")
    parser.add_argument("--interval", type=float, default=15.0)
    parser.add_argument("--jitter", type=float, default=1.0)
    parser.add_argument("--timeout", type=float, default=3.0)
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    print(
        f"[{utc_now()}] Starting lab-only simulated beacon -> "
        f"http://{args.host}:{args.port}/api/v1/checkin (interval={args.interval}s +/- {args.jitter}s)",
        flush=True,
    )

    seq = 1
    while RUNNING:
        send_checkin(args.host, args.port, args.tag, seq, args.timeout)
        seq += 1
        sleep_s = max(1.0, args.interval + random.uniform(-args.jitter, args.jitter))
        end_at = time.monotonic() + sleep_s
        while RUNNING and time.monotonic() < end_at:
            time.sleep(min(0.5, max(0.0, end_at - time.monotonic())))

    return 0


if __name__ == "__main__":
    sys.exit(main())
