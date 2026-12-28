#!/usr/bin/env python3
"""configs/emit_otlp.py — Emits OTLP/HTTP JSON Security Logs (/v1/logs) & Threat Metrics (/v1/metrics)."""
import json
import os
import time
import urllib.request

OTEL_BASE = os.environ.get("OTEL_HTTP_ENDPOINT", "http://172.16.86.10:4318").rstrip("/")


def post_otlp(path: str, body: dict) -> int:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        f"{OTEL_BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def main():
    now_ns = str(int(time.time() * 1_000_000_000))
    events = [
        (17, "ERROR", "BGP_PREFIX_HIJACK_ALERT: unauthorized AS65999 announcement on eth0"),
        (17, "ERROR", "SSH_BRUTE_FORCE_BLOCKED: 42 failed keys from 10.86.30.10"),
        (13, "WARN",  "TLS_CERT_EXPIRING: edge-gw-01 certificate expires in 7 days"),
        (9,  "INFO",  "CONFIG_DRIFT_CHECK_PASSED: core-r1 and core-r2 compliant"),
    ]
    log_payload = {
        "resourceLogs": [{
            "resource": {
                "attributes": [
                    {"key": "service.name", "value": {"stringValue": "prod-edge-sensor"}},
                    {"key": "host.ip", "value": {"stringValue": "10.86.10.10"}},
                ]
            },
            "scopeLogs": [{
                "scope": {"name": "secops.pipeline", "version": "1.0.0"},
                "logRecords": [
                    {
                        "timeUnixNano": now_ns,
                        "severityNumber": sev_num,
                        "severityText": sev_txt,
                        "body": {"stringValue": msg},
                        "attributes": [
                            {"key": "sensor.zone", "value": {"stringValue": "prod-app"}},
                        ],
                    }
                    for sev_num, sev_txt, msg in events
                ],
            }],
        }]
    }

    metric_payload = {
        "resourceMetrics": [{
            "resource": {
                "attributes": [
                    {"key": "service.name", "value": {"stringValue": "prod-edge-sensor"}},
                ]
            },
            "scopeMetrics": [{
                "scope": {"name": "secops.metrics", "version": "1.0.0"},
                "metrics": [
                    {
                        "name": "firewall_blocked_flows",
                        "description": "Count of blocked threat flows reported by edge sensor",
                        "unit": "1",
                        "sum": {
                            "aggregationTemporality": 2,
                            "isMonotonic": True,
                            "dataPoints": [{
                                "startTimeUnixNano": now_ns,
                                "timeUnixNano": now_ns,
                                "asInt": "42",
                                "attributes": [{"key": "rule", "value": {"stringValue": "drop_wan_spoofer"}}],
                            }],
                        },
                    },
                    {
                        "name": "critical_alerts_active",
                        "description": "Active critical SecOps alerts",
                        "unit": "1",
                        "gauge": {
                            "dataPoints": [{
                                "timeUnixNano": now_ns,
                                "asInt": "2",
                                "attributes": [{"key": "severity", "value": {"stringValue": "critical"}}],
                            }],
                        },
                    },
                ],
            }],
        }]
    }

    rc_logs = post_otlp("/v1/logs", log_payload)
    rc_metrics = post_otlp("/v1/metrics", metric_payload)
    print(json.dumps({"logs_http": rc_logs, "metrics_http": rc_metrics, "events_sent": len(events)}))


if __name__ == "__main__":
    main()
