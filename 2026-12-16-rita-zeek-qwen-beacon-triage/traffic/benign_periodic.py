#!/usr/bin/env python3
"""
Benign periodic control traffic generator for `wkstn2` (10.20.0.20).

SAFETY GUARD: Only communicates with RFC 5737 TEST-NET-2 (198.51.100.0/24)
inside the isolated GNS3 lab.

Purpose: Generates a strongly periodic, consistent-size APT repository metadata
polling flow so RITA v5 scores it as periodic, forcing the local LLM to use
Zeek HTTP/DNS context to distinguish benign periodic automation from the
simulated C2 beacon on wkstn1.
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
    print(f"[{utc_now()}] Received signal {signum}, stopping benign periodic poller.", flush=True)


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


def poll_once(hostname: str, port: int, path: str, seq: int, timeout: float) -> None:
    t0 = time.monotonic()
    try:
        resolved_ip = resolve_lab_host(hostname, port)
        conn = http.client.HTTPConnection(resolved_ip, port=port, timeout=timeout)
        try:
            headers = {
                "Host": hostname,
                "User-Agent": "Debian APT-HTTP/1.3 (2.7.14)",
                "Accept": "*/*",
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Lab-only benign periodic APT-like poller.")
    parser.add_argument("--host", default="updates.corp-lab.example")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--path", default="/dists/noble/InRelease")
    parser.add_argument("--interval", type=float, default=20.0)
    parser.add_argument("--jitter", type=float, default=0.5)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    print(
        f"[{utc_now()}] Starting benign periodic control poller -> "
        f"http://{args.host}:{args.port}{args.path} (interval={args.interval}s +/- {args.jitter}s)",
        flush=True,
    )

    seq = 1
    while RUNNING:
        poll_once(args.host, args.port, args.path, seq, args.timeout)
        seq += 1
        sleep_s = max(1.0, args.interval + random.uniform(-args.jitter, args.jitter))
        end_at = time.monotonic() + sleep_s
        while RUNNING and time.monotonic() < end_at:
            time.sleep(min(0.5, max(0.0, end_at - time.monotonic())))

    return 0


if __name__ == "__main__":
    sys.exit(main())
