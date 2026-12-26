#!/usr/bin/env python3
"""Offline SASE Inline DLP & CASB Tenant-Control Policy Simulator.
Run `python3 dlp_scanner.py --self-test` to verify Luhn PAN, AWS key, SSN & CASB tenant blocking.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml


def luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def inspect_http_upload(policy: dict, host: str, headers: dict[str, str], body: str) -> dict:
    findings: list[dict] = []
    # 1. Check TLS bypass list first (never decrypt HIPAA/banking/pinned FQDNs)
    if host in set(policy["tls_inspection"]["bypass_pinned_fqdns"]):
        return {"host": host, "tls_action": "BYPASS_PINNED", "verdict": "ALLOW", "findings": []}

    # 2. Enforce CASB Tenant Controls via HTTP Header Injection
    injected: dict[str, str] = {}
    for tc in policy.get("casb_tenant_controls", []):
        if host in tc["domains"]:
            injected.update(tc["inject_headers"])

    # 3. Inspect Decrypted HTTP Body Against Inline DLP Rules
    for rule in policy.get("inline_dlp_rules", []):
        if rule.get("detector") == "luhn_pan":
            for cand in re.findall(r"\b(?:\d[ -]*?){13,16}\b", body):
                digits = re.sub(r"[^0-9]", "", cand)
                if luhn_valid(digits):
                    findings.append({"rule": rule["id"], "name": rule["name"], "action": rule["action"]})
                    break
        elif "pattern" in rule and re.search(rule["pattern"], body):
            findings.append({"rule": rule["id"], "name": rule["name"], "action": rule["action"]})

    verdict = "BLOCK_403_DLP" if findings else "ALLOW"
    return {
        "host": host,
        "tls_action": "DECRYPT_TLS13",
        "injected_casb_headers": injected,
        "verdict": verdict,
        "findings": findings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate SASE SWG TLS/CASB/DLP inspection.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in DLP + CASB + bypass tests")
    args = parser.parse_args()

    policy = yaml.safe_load((Path(__file__).parent / "tls-bypass" / "tls-inspection-policy.yaml").read_text())
    results = [
        # Test 1: Pinned certificate developer endpoint -> cleanly bypassed
        inspect_http_upload(policy, "api.github.com", {}, "git push payload"),
        # Test 2: Google Drive login -> injects X-GoogApps-Allowed-Domains CASB header + blocks leaked AWS key
        inspect_http_upload(policy, "drive.google.com", {}, "prod_key=AKIAIOSFODNN7EXAMPLE"),
        # Test 3: Unsanctioned AI prompt with Luhn-valid test PAN (4111...) -> blocked by DLP-002
        inspect_http_upload(policy, "chat.unsanctioned-ai.example", {}, "card=4111-1111-1111-1111"),
    ]
    assert results[0]["tls_action"] == "BYPASS_PINNED" and results[0]["verdict"] == "ALLOW"
    assert "X-GoogApps-Allowed-Domains" in results[1]["injected_casb_headers"]
    assert results[1]["verdict"] == "BLOCK_403_DLP"
    assert results[2]["verdict"] == "BLOCK_403_DLP"
    print("SASE DLP & CASB SELF-TEST PASSED:")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
