#!/usr/bin/env python3
"""configs/push_and_hunt.py — Pushes structured SecOps telemetry into Grafana Loki & runs LogQL threat hunts."""
import json
import sys
import time
import urllib.parse
import urllib.request

LOKI_URL = sys.argv[2] if len(sys.argv) > 2 else "http://172.16.69.10:3100"
MODE = sys.argv[1] if len(sys.argv) > 1 else "push"


def push_events():
    now_ns = time.time_ns()
    payload = {
        "streams": [
            {
                "stream": {"job": "secops-sensor", "env": "prod", "severity": "info"},
                "values": [
                    [str(now_ns - 4_000_000_000), '{"event":"HEALTH_OK","src":"10.69.10.10","msg":"heartbeat normal"}'],
                    [str(now_ns - 3_000_000_000), '{"event":"TLS_SESSION","src":"10.69.10.10","msg":"client cert verified"}'],
                ],
            },
            {
                "stream": {"job": "secops-sensor", "env": "prod", "severity": "warn"},
                "values": [
                    [str(now_ns - 2_000_000_000), '{"event":"FW_PORT_SCAN","src":"198.51.100.77","msg":"blocked port sweep"}'],
                ],
            },
            {
                "stream": {"job": "secops-sensor", "env": "prod", "severity": "critical"},
                "values": [
                    [str(now_ns - 1_500_000_000), '{"event":"SSH_BRUTEFORCE","src":"203.0.113.44","msg":"25 failed root logins"}'],
                    [str(now_ns - 1_000_000_000), '{"event":"PRIV_ESC","src":"10.69.10.42","msg":"unexpected sudoers write detected"}'],
                    [str(now_ns - 500_000_000), '{"event":"PRIV_ESC","src":"10.69.10.42","msg":"shadow file read attempt blocked"}'],
                ],
            },
        ]
    }
    req = urllib.request.Request(
        f"{LOKI_URL}/loki/api/v1/push",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        print(json.dumps({"status": r.status, "pushed_events": 6}))


def query_range(logql: str):
    now_ns = time.time_ns()
    params = urllib.parse.urlencode({
        "query": logql,
        "start": str(now_ns - 600_000_000_000),
        "end": str(now_ns + 60_000_000_000),
        "limit": "50",
    })
    with urllib.request.urlopen(f"{LOKI_URL}/loki/api/v1/query_range?{params}", timeout=10) as r:
        print(r.read().decode())


def query_instant(logql: str):
    params = urllib.parse.urlencode({"query": logql})
    with urllib.request.urlopen(f"{LOKI_URL}/loki/api/v1/query?{params}", timeout=10) as r:
        print(r.read().decode())


if __name__ == "__main__":
    if MODE == "push":
        push_events()
    elif MODE == "hunt":
        query_range('{job="secops-sensor",severity="critical"} |= "PRIV_ESC"')
    elif MODE == "count":
        query_instant('sum(count_over_time({job="secops-sensor"}[10m]))')
    elif MODE == "spoof-check":
        query_range('{job="wan-forged"}')
    else:
        raise SystemExit(f"Unknown mode: {MODE}")
