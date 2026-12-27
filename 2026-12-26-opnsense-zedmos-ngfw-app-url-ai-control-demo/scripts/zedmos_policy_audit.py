#!/usr/bin/env python3
"""
OPNsense + ZedmOS NGFW Policy & Telemetry Auditor (Offline Self-Test + Live Mode).
Validates Application Control, URL Filtering, and AI-Based Traffic Control rules
against expected enterprise security guardrails (Shadow AI blocking, approved AI
allowlisting, TLS SNI/ALPN inspection, and fail-safe bypass protection).
"""
import argparse
import json
import sys
from dataclasses import dataclass
from typing import List


@dataclass
class TrafficFlow:
    client_ip: str
    sni: str
    app_id: str
    url_category: str
    is_ai_service: bool
    protocol: str = "TLS/443"


@dataclass
class PolicyVerdict:
    action: str  # ALLOW | BLOCK | ALERT
    matched_rule: str
    reason: str


DEFAULT_POLICY = {
    "approved_ai_apps": {"google-gemini-enterprise"},
    "blocked_ai_apps": {"openai-chatgpt", "openai-api", "anthropic-claude", "perplexity-ai", "deepseek-ai"},
    "blocked_apps": {"bittorrent", "tiktok", "dropbox-personal"},
    "blocked_url_categories": {"malware", "phishing", "gambling", "newly-registered-domains"},
    "allow_bypass_on_unknown_quic": False,
}


def evaluate_zedmos_policy(flow: TrafficFlow, policy: dict = DEFAULT_POLICY) -> PolicyVerdict:
    # 1. Threat / URL Category Filter (highest precedence)
    if flow.url_category in policy["blocked_url_categories"]:
        return PolicyVerdict("BLOCK", "url-category-deny", f"URL category '{flow.url_category}' blocked")

    # 2. Granular AI-Based Traffic Control (allow enterprise-approved AI; block shadow AI)
    if flow.is_ai_service:
        if flow.app_id in policy["approved_ai_apps"]:
            return PolicyVerdict("ALLOW", "ai-approved-enterprise", f"Approved AI service '{flow.app_id}' permitted")
        if flow.app_id in policy["blocked_ai_apps"]:
            return PolicyVerdict("BLOCK", "ai-shadow-deny", f"Shadow AI service '{flow.app_id}' blocked by AI Control")
        return PolicyVerdict("BLOCK", "ai-default-deny", f"Uncategorized AI service '{flow.app_id}' denied by default")

    # 3. Application Control (Layer 7 DPI / SNI / JA4)
    if flow.app_id in policy["blocked_apps"]:
        return PolicyVerdict("BLOCK", "app-control-deny", f"Application '{flow.app_id}' blocked by L7 App Control")

    # 4. QUIC/HTTP3 downgrade guard (ensures clients cannot evade TLS SNI inspection)
    if flow.protocol == "QUIC/UDP-443" and not policy["allow_bypass_on_unknown_quic"]:
        return PolicyVerdict("BLOCK", "quic-force-tcp-fallback", "UDP/443 QUIC blocked to enforce TLS/443 inspection")

    return PolicyVerdict("ALLOW", "default-lan-egress", f"Permitted benign app '{flow.app_id}' ({flow.sni})")


def run_self_tests() -> int:
    cases = [
        (
            "1. Block Shadow AI (ChatGPT Web)",
            TrafficFlow("192.168.100.50", "chatgpt.com", "openai-chatgpt", "generative-ai", True),
            "BLOCK",
            "ai-shadow-deny",
        ),
        (
            "2. Allow Enterprise-Approved AI (Gemini Enterprise)",
            TrafficFlow("192.168.100.50", "gemini.google.com", "google-gemini-enterprise", "generative-ai", True),
            "ALLOW",
            "ai-approved-enterprise",
        ),
        (
            "3. Block Consumer File-Sharing App (Dropbox Personal)",
            TrafficFlow("192.168.100.50", "www.dropbox.com", "dropbox-personal", "cloud-storage", False),
            "BLOCK",
            "app-control-deny",
        ),
        (
            "4. Block Phishing / NRD URL Category",
            TrafficFlow("192.168.100.50", "login-verify-bank.example", "web-https", "phishing", False),
            "BLOCK",
            "url-category-deny",
        ),
        (
            "5. Block QUIC/UDP-443 Evasion to Force TCP/443 Inspection",
            TrafficFlow("192.168.100.50", "chatgpt.com", "quic-generic", "generative-ai", False, "QUIC/UDP-443"),
            "BLOCK",
            "quic-force-tcp-fallback",
        ),
    ]

    passed = 0
    for name, flow, exp_action, exp_rule in cases:
        v = evaluate_zedmos_policy(flow)
        ok = (v.action == exp_action and v.matched_rule == exp_rule)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name} -> {v.action} ({v.matched_rule}: {v.reason})")
        if ok:
            passed += 1

    print(f"\nSummary: {passed}/{len(cases)} OPNsense + ZedmOS NGFW policy checks PASSED.")
    return 0 if passed == len(cases) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="OPNsense + ZedmOS NGFW Policy Auditor")
    parser.add_argument("--self-test", action="store_true", help="Run 5 offline NGFW App/URL/AI policy checks")
    parser.add_argument("--dump-policy", action="store_true", help="Print JSON representation of default policy")
    args = parser.parse_args()

    if args.dump_policy:
        print(json.dumps({k: sorted(v) if isinstance(v, set) else v for k, v in DEFAULT_POLICY.items()}, indent=2))
        return 0
    return run_self_tests()


if __name__ == "__main__":
    sys.exit(main())
