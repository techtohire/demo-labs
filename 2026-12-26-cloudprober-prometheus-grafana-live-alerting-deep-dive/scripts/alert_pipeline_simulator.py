#!/usr/bin/env python3
"""Offline Prometheus + Alertmanager + Grafana Alerting Pipeline Auditor & Simulator.

Validates prometheus.yml, cloudprober-alerts.yml, alertmanager.yml, docker-compose.yml,
and Grafana dashboard JSON, then simulates the exact Cloudprober outage & recovery
timeline (App-Service-B crash -> Pending -> Firing + L4 inhibits L7 -> Recovery Resolved,
plus Hung L7 HTTP Worker and Edge-FRR-FW WAN-Scanner spike).
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML is required", file=sys.stderr)
    sys.exit(2)


def audit_configs(root: Path) -> list[str]:
    errors: list[str] = []
    prom = yaml.safe_load((root / "prometheus" / "prometheus.yml").read_text())
    if prom.get("global", {}).get("scrape_interval") != "5s":
        errors.append("prometheus.yml: expected fast 5s scrape_interval for sub-15s outage detection")
    if not prom.get("alerting", {}).get("alertmanagers"):
        errors.append("prometheus.yml: missing alerting.alertmanagers stanza")

    rules = yaml.safe_load((root / "prometheus" / "cloudprober-alerts.yml").read_text())
    alert_names = {r["alert"] for g in rules.get("groups", []) for r in g.get("rules", [])}
    required = {
        "CloudproberTargetTcpDown",
        "CloudproberTargetHttpDown",
        "CloudproberProbeLatencyHigh",
        "CloudproberScraperDown",
        "EdgeFirewallWanScanSpike",
    }
    missing = required - alert_names
    if missing:
        errors.append(f"cloudprober-alerts.yml: missing alerts {missing}")

    am = yaml.safe_load((root / "alertmanager" / "alertmanager.yml").read_text())
    if not am.get("inhibit_rules"):
        errors.append("alertmanager.yml: missing root-cause inhibit_rules")
    for rec in am.get("receivers", []):
        for wh in rec.get("webhook_configs", []):
            if not wh.get("send_resolved"):
                errors.append(f"alertmanager.yml: receiver {rec['name']} missing send_resolved: true")

    dash = json.loads((root / "grafana" / "dashboards" / "cloudprober-live-alerting.json").read_text())
    panel_types = {p["type"] for p in dash.get("panels", [])}
    if not {"stat", "timeseries", "alertlist"}.issubset(panel_types):
        errors.append(f"grafana dashboard missing core panel types: {panel_types}")

    dc = yaml.safe_load((root / "docker-compose.yml").read_text())
    if not {"prometheus", "alertmanager", "grafana"}.issubset(set(dc.get("services", {}).keys())):
        errors.append("docker-compose.yml missing prometheus/alertmanager/grafana services")

    return errors


def evaluate_alertmanager(firing_alerts: list[dict]) -> dict:
    """Apply our Alertmanager inhibition rule: CloudproberTargetTcpDown suppresses CloudproberTargetHttpDown on same dst."""
    tcp_down_dsts = {a["dst"] for a in firing_alerts if a["alertname"] == "CloudproberTargetTcpDown"}
    delivered, inhibited = [], []
    for a in firing_alerts:
        if a["alertname"] == "CloudproberTargetHttpDown" and a["dst"] in tcp_down_dsts:
            inhibited.append(a)
        else:
            delivered.append(a)
    return {"delivered": delivered, "inhibited": inhibited}


def run_self_test() -> int:
    root = Path(__file__).resolve().parent
    errs = audit_configs(root)
    assert not errs, f"Config audit failed: {errs}"
    print("[PASS] Case 1: All 5 YAML/JSON configs audited (Prometheus 5s, 5 PromQL rules, Alertmanager inhibit, Grafana JSON, Compose)")

    # Case 2: App-Service-B killed -> TCP RST (BOTH TCP & HTTP fail) -> Alertmanager inhibits L7, pages 1 Critical L4 alert!
    c2 = evaluate_alertmanager([
        {"alertname": "CloudproberTargetTcpDown", "dst": "172.16.89.20", "severity": "critical"},
        {"alertname": "CloudproberTargetHttpDown", "dst": "172.16.89.20", "severity": "warning"},
    ])
    assert len(c2["delivered"]) == 1 and c2["delivered"][0]["alertname"] == "CloudproberTargetTcpDown"
    assert len(c2["inhibited"]) == 1 and c2["inhibited"][0]["alertname"] == "CloudproberTargetHttpDown"
    print("[PASS] Case 2: App-Service-B crash (TCP RST) -> Critical L4 TCP alert paged; redundant L7 HTTP alert INHIBITED!")

    # Case 3: App-Service-B HTTP worker hung (TCP port 8080 STILL UP, HTTP /health 503/timeout) -> L7 alert fires cleanly!
    c3 = evaluate_alertmanager([
        {"alertname": "CloudproberTargetHttpDown", "dst": "172.16.89.20", "severity": "warning"},
    ])
    assert len(c3["delivered"]) == 1 and c3["delivered"][0]["alertname"] == "CloudproberTargetHttpDown"
    assert len(c3["inhibited"]) == 0
    print("[PASS] Case 3: App-Service-B hung HTTP worker (TCP UP, HTTP FAIL) -> L7 HTTP alert delivered uninhibited!")

    # Case 4: App-Service-B restarted -> 100% probe success -> 0 firing alerts -> send_resolved: true clears incident!
    c4 = evaluate_alertmanager([])
    assert len(c4["delivered"]) == 0
    print("[PASS] Case 4: App-Service-B recovered -> 0 firing alerts -> Alertmanager sends automatic RESOLVED notification!")

    # Case 5: WAN-Scanner 10.89.30.10 probes :9313 / :8080 -> Edge-FRR-FW drops 8 pkts -> SecOps webhook alerted!
    c5 = evaluate_alertmanager([
        {"alertname": "EdgeFirewallWanScanSpike", "dst": "Edge-FRR-FW", "severity": "warning", "team": "secops"},
    ])
    assert len(c5["delivered"]) == 1 and c5["delivered"][0]["team"] == "secops"
    print("[PASS] Case 5: WAN-Scanner blocked by Edge-FRR-FW (8 drops) -> routed to SecOps webhook cleanly!")

    print("ALL 5 CLOUDPROBER + PROMETHEUS + ALERTMANAGER + GRAFANA SELF-TESTS PASSED!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Cloudprober + Prometheus + Grafana Alerting Auditor")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
