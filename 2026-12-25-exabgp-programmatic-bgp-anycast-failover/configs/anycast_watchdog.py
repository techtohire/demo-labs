#!/usr/bin/env python3
"""configs/anycast_watchdog.py — ExaBGP API health-check daemon for Anycast-Edge-A.

Polls local http://127.0.0.1:8080/health every 1s:
  - HTTP 200 -> announces 198.51.100.42/32 next-hop 172.16.42.10 via ExaBGP stdout API
  - Non-200 / error -> immediately withdraws 198.51.100.42/32 so Core-FRR-Router fails over to Edge-B!
"""
import sys
import time
import urllib.request
from datetime import datetime, timezone

LOG_PATH = "/tmp/anycast-watchdog.log"
HEALTH_URL = "http://127.0.0.1:8080/health"
ANNOUNCE_CMD = "announce route 198.51.100.42/32 next-hop 172.16.42.10"
WITHDRAW_CMD = "withdraw route 198.51.100.42/32 next-hop 172.16.42.10"


def log(msg: str):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(LOG_PATH, "a") as fh:
        fh.write(f"{ts} {msg}\n")


def is_healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def main():
    state = None
    time.sleep(1.5)
    while True:
        healthy = is_healthy()
        if healthy and state != "UP":
            sys.stdout.write(ANNOUNCE_CMD + "\n")
            sys.stdout.flush()
            log(f"STATE=UP cmd='{ANNOUNCE_CMD}'")
            state = "UP"
        elif not healthy and state != "DOWN":
            sys.stdout.write(WITHDRAW_CMD + "\n")
            sys.stdout.flush()
            log(f"STATE=DOWN cmd='{WITHDRAW_CMD}'")
            state = "DOWN"
        time.sleep(1.0)


if __name__ == "__main__":
    main()
