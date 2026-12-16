#!/usr/bin/env python3
"""
Randomized normal intranet browsing generator for `wkstn1` and `wkstn2`.

SAFETY GUARD: Only communicates with RFC 5737 TEST-NET-2 (198.51.100.0/24)
inside the isolated GNS3 lab.

Generates irregular intervals (8-35s sleeps + occasional short page bursts) and
varied HTTP response sizes across portal.corp-lab.example (198.51.100.20:80) so
normal traffic contrasts clearly with periodic flows in Zeek + RITA v5.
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
PORTAL_PATHS = [
    "/",
    "/docs/onboarding.html",
    "/news/weekly.html",
    "/assets/handbook.txt",
    "/api/catalog.json",
]
RUNNING = True


def _handle_stop(signum, _frame):
    global RUNNING
    RUNNING = False
    print(f"[{utc_now()}] Received signal {signum}, stopping normal browsing generator.", flush=True)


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


def fetch_page(hostname: str, port: int, path: str, seq: int, timeout: float) -> None:
    t0 = time.monotonic()
    try:
        resolved_ip = resolve_lab_host(hostname, port)
        conn = http.client.HTTPConnection(resolved_ip, port=port, timeout=timeout)
        try:
            headers = {
                "Host": hostname,
                "User-Agent": "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                "Connection": "close",
            }
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            body = resp.read()
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            print(
                f"[{utc_now()}] seq={seq} dst={resolved_ip}:{port}{path} status={resp.status} "
                f"bytes={len(body)} elapsed_ms={elapsed_ms:.1f}",
                flush=True,
            )
        finally:
            conn.close()
    except Exception as exc:
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        print(
            f"[{utc_now()}] seq={seq} dst={hostname}:{port}{path} ERROR={type(exc).__name__}: {exc} "
            f"elapsed_ms={elapsed_ms:.1f}",
            flush=True,
        )


def sleep_interruptible(seconds: float) -> None:
    end_at = time.monotonic() + seconds
    while RUNNING and time.monotonic() < end_at:
        time.sleep(min(0.5, max(0.0, end_at - time.monotonic())))


def main() -> int:
    parser = argparse.ArgumentParser(description="Lab-only randomized normal browsing generator.")
    parser.add_argument("--host", default="portal.corp-lab.example")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--min-sleep", type=float, default=8.0)
    parser.add_argument("--max-sleep", type=float, default=35.0)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    print(
        f"[{utc_now()}] Starting randomized normal browser -> http://{args.host}:{args.port} "
        f"(sleep={args.min_sleep}-{args.max_sleep}s)",
        flush=True,
    )

    seq = 1
    while RUNNING:
        # Simulate occasional human multi-click burst (1-3 pages), then irregular pause
        burst = random.choices([1, 2, 3], weights=[0.55, 0.30, 0.15])[0]
        for b in range(burst):
            if not RUNNING:
                break
            path = random.choice(PORTAL_PATHS)
            fetch_page(args.host, args.port, path, seq, args.timeout)
            seq += 1
            if b < burst - 1:
                sleep_interruptible(random.uniform(1.0, 3.5))

        sleep_interruptible(random.uniform(args.min_sleep, args.max_sleep))

    return 0


if __name__ == "__main__":
    sys.exit(main())
