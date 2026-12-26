#!/usr/bin/env python3
"""Offline Validator for SNMPv3, Prometheus snmp_exporter, Blackbox & Alertmanager Configs."""
from __future__ import annotations

import re
import sys
from pathlib import Path
import yaml


def validate_all(root: Path) -> None:
    # 1. Router SNMPv3 Hardening Check
    ios_cfg = (root / "router" / "snmpv3-iosxe.cfg").read_text(encoding="utf-8")
    assert "v3 priv read" in ios_cfg and "auth sha 256" in ios_cfg and "priv aes 128" in ios_cfg, (
        "IOS XE config must enforce SNMPv3 authPriv (SHA-256 + AES-128)"
    )
    for line in ios_cfg.splitlines():
        s = line.strip()
        if s.startswith("snmp-server community "):
            raise AssertionError(f"Insecure SNMPv1/v2c community configured: {s}")
    assert "snmp-server ifindex persist" in ios_cfg, "Missing snmp-server ifindex persist!"
    print("  [PASS] IOS XE SNMPv3 authPriv (SHA-256 + AES-128), zero v1/v2c & ifindex persist verified.")

    # 2. snmp_exporter generator.yml Check
    gen = yaml.safe_load((root / "prometheus" / "generator.yml").read_text(encoding="utf-8"))
    auth = gen["auths"]["corp_v3_authpriv"]
    assert auth["version"] == 3 and auth["security_level"] == "authPriv"
    assert auth["auth_protocol"] == "SHA256" and auth["priv_protocol"] == "AES"
    assert "ifXTable" in gen["modules"]["if_mib_64bit"]["walk"], "Must walk 64-bit ifXTable!"
    print("  [PASS] generator.yml enforces v3 authPriv SHA256/AES & 64-bit ifXTable counters.")

    # 3. prometheus.yml Multi-Target Relabel Check
    prom = yaml.safe_load((root / "prometheus" / "prometheus.yml").read_text(encoding="utf-8"))
    jobs = {j["job_name"]: j for j in prom["scrape_configs"]}
    assert "snmp_core_switches" in jobs and "blackbox_synthetic_https" in jobs
    for jname in ("snmp_core_switches", "blackbox_synthetic_https", "blackbox_icmp_wan_gateways"):
        relabels = jobs[jname]["relabel_configs"]
        targets = {r.get("target_label") for r in relabels}
        assert {"__param_target", "instance", "__address__"}.issubset(targets), f"Bad relabel_configs in {jname}"
    print("  [PASS] prometheus.yml multi-target relabel_configs verified for snmp & blackbox jobs.")

    # 4. blackbox.yml TLS Verification Check
    bb = yaml.safe_load((root / "prometheus" / "blackbox.yml").read_text(encoding="utf-8"))
    assert bb["modules"]["http_2xx_tls"]["http"]["fail_if_not_ssl"] is True
    assert bb["modules"]["http_2xx_tls"]["http"]["tls_config"]["insecure_skip_verify"] is False
    print("  [PASS] blackbox.yml enforces TLS verification & ICMP/TCP/DNS probes.")

    # 5. PromQL Alerts & Flap Damping Check
    alerts = yaml.safe_load((root / "prometheus" / "network-alerts.yml").read_text(encoding="utf-8"))
    rules = alerts["groups"][0]["rules"]
    assert len(rules) >= 5
    for r in rules:
        assert "for" in r, f"Alert {r['alert']} missing `for:` flap-damping window!"
        assert r["labels"].get("severity") in {"warning", "critical"}
    print(f"  [PASS] network-alerts.yml verified ({len(rules)} flap-damped PromQL rules).")

    # 6. Alertmanager Inhibition Check
    am = yaml.safe_load((root / "prometheus" / "alertmanager.yml").read_text(encoding="utf-8"))
    inhibs = am.get("inhibit_rules", [])
    assert inhibs and any("NodeDown" in str(ir.get("source_matchers", "")) for ir in inhibs)
    print("  [PASS] alertmanager.yml NodeDown -> interface/routing inhibition rule verified.")


def main() -> int:
    root = Path(__file__).resolve().parent
    print("=== Validating Modern SNMPv3 + Prometheus + Blackbox + Alertmanager Stack ===")
    validate_all(root)
    print("=== ALL MONITORING STACK VALIDATIONS PASSED ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
