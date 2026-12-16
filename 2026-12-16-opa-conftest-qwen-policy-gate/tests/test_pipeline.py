#!/usr/bin/env python3
"""Python verification assertions for the OPA + Conftest + Qwen live E2E pipeline.

Checks:
  1. Schema v1.0 parity across baseline, compliant, and rollback live exports
     (and parity between live_baseline and live_rollback, plus configs/live).
  2. Seeded baseline weaknesses vs compliant hardening vs rollback restoration.
  3. policy/policygen_log.json 3-round OPA error-catching loop integrity.
  4. Audit JSON + Markdown report integrity (20/20 violations explained,
     applied_changes=False, validator flags recorded).
  5. Strict secret redaction audit across all test outputs and observed_run.log:
     reads LLM_BASE_URL / LLM_API_KEY from .env in memory (NEVER prints them)
     and asserts ZERO occurrences in any output artifact or log file.
  6. Writes a structured summary JSON to <out-dir>/e2e_summary.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Tuple


REQUIRED_TOP_KEYS = {
    "schema_version",
    "device",
    "platform",
    "role",
    "management_ip",
    "wan_interface",
    "ssh",
    "insecure_services",
    "logging",
    "ntp",
    "bgp",
    "ospf",
    "firewall",
}

DEVICES = ("vyos-r1", "frr-core", "vyos-r2")


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise AssertionError(f"Expected JSON file missing: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def parse_env_secrets(env_path: Path) -> List[Tuple[str, str]]:
    """Extract secret tokens from .env for redaction verification. NEVER print values."""
    secrets: List[Tuple[str, str]] = []
    if not env_path.is_file():
        return secrets
    raw: Dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        if s.startswith("export "):
            s = s[len("export "):].strip()
        k, v = s.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        raw[k] = v

    api_key = raw.get("LLM_API_KEY", "").strip()
    if api_key and "REPLACE-WITH-YOUR" not in api_key:
        secrets.append(("LLM_API_KEY", api_key))

    base_url = raw.get("LLM_BASE_URL", "").strip().rstrip("/")
    if base_url and "REPLACE-WITH-YOUR" not in base_url:
        secrets.append(("LLM_BASE_URL", base_url))
        parsed = urllib.parse.urlparse(base_url)
        if parsed.netloc:
            secrets.append(("LLM_BASE_URL_NETLOC", parsed.netloc))
        if parsed.hostname and len(parsed.hostname) >= 4:
            secrets.append(("LLM_BASE_URL_HOST", parsed.hostname))

    return secrets


def assert_schema_v1(doc: Dict[str, Any], expected_device: str) -> None:
    missing = REQUIRED_TOP_KEYS - set(doc.keys())
    assert not missing, f"{expected_device}: missing top-level keys {sorted(missing)}"
    assert doc["schema_version"] == "1.0", f"{expected_device}: schema_version={doc['schema_version']}"
    assert doc["device"] == expected_device, f"expected device={expected_device}, got {doc['device']}"
    assert isinstance(doc["ssh"], dict)
    assert isinstance(doc["ssh"]["listen_addresses"], list)
    assert isinstance(doc["insecure_services"], dict)
    assert isinstance(doc["logging"]["remote_syslog_hosts"], list)
    assert isinstance(doc["ntp"]["servers"], list)
    assert isinstance(doc["bgp"]["neighbors"], list)
    assert isinstance(doc["ospf"]["passive_interfaces"], list)
    assert isinstance(doc["firewall"]["wan_input_rules"], list)


def check_live_exports(lab_dir: Path, out_dir: Path) -> Dict[str, Any]:
    baseline_dir = out_dir / "live_baseline"
    compliant_dir = out_dir / "live_compliant"
    rollback_dir = out_dir / "live_rollback"
    configs_live_dir = lab_dir / "configs" / "live"

    summary: Dict[str, Any] = {"devices": {}}

    for dev in DEVICES:
        base_doc = load_json(baseline_dir / f"{dev}.json")
        comp_doc = load_json(compliant_dir / f"{dev}.json")
        rb_doc = load_json(rollback_dir / f"{dev}.json")

        for label, doc in (("baseline", base_doc), ("compliant", comp_doc), ("rollback", rb_doc)):
            assert_schema_v1(doc, dev)

        # Rollback must match baseline exactly!
        assert rb_doc == base_doc, (
            f"{dev}: live_rollback JSON does not match live_baseline JSON!\n"
            f"baseline={base_doc}\nrollback={rb_doc}"
        )

        # Verify configs/live matches baseline after Stage 6 re-sync
        if (configs_live_dir / f"{dev}.json").is_file():
            live_doc = load_json(configs_live_dir / f"{dev}.json")
            assert_schema_v1(live_doc, dev)
            assert live_doc == base_doc, f"{dev}: configs/live does not match baseline after rollback"

        # Verify seeded weaknesses in baseline
        assert base_doc["logging"]["remote_syslog_hosts"] == [], f"{dev}: baseline should have no syslog"
        assert base_doc["ntp"]["servers"] == [], f"{dev}: baseline should have no ntp"
        assert base_doc["management_ip"] not in base_doc["ssh"]["listen_addresses"], (
            f"{dev}: baseline ssh should not be restricted to mgmt IP"
        )

        # Verify compliant hardening
        assert comp_doc["ssh"]["listen_addresses"] == [comp_doc["management_ip"]], (
            f"{dev}: compliant ssh.listen_addresses={comp_doc['ssh']['listen_addresses']}"
        )
        assert "10.20.0.50" in comp_doc["logging"]["remote_syslog_hosts"], f"{dev}: compliant syslog missing 10.20.0.50"
        assert "10.20.0.50" in comp_doc["ntp"]["servers"], f"{dev}: compliant ntp missing 10.20.0.50"
        assert comp_doc["insecure_services"]["telnet_enabled"] is False
        assert comp_doc["insecure_services"]["http_api_enabled"] is False
        assert comp_doc["insecure_services"]["http_mgmt_enabled"] is False

        if comp_doc["wan_interface"] is not None:
            assert base_doc["firewall"]["wan_input_default_action"] == "accept"
            assert comp_doc["firewall"]["wan_input_default_action"] == "drop"
            assert any(r.get("action") == "accept" for r in comp_doc["firewall"]["wan_input_rules"])

        if comp_doc["bgp"]["enabled"]:
            assert len(comp_doc["bgp"]["neighbors"]) >= 1
            for nbr in comp_doc["bgp"]["neighbors"]:
                assert nbr["has_password"] is True, f"{dev}: compliant BGP peer missing password"
                assert isinstance(nbr["maximum_prefix"], int) and 0 < nbr["maximum_prefix"] <= 10000
                assert isinstance(nbr["description"], str) and nbr["description"].strip() != ""
            for nbr in base_doc["bgp"]["neighbors"]:
                assert nbr["has_password"] is False, f"{dev}: baseline BGP peer should lack password"
                assert nbr["maximum_prefix"] is None, f"{dev}: baseline BGP peer should lack max-prefix"

        summary["devices"][dev] = {
            "platform": base_doc["platform"],
            "role": base_doc["role"],
            "management_ip": base_doc["management_ip"],
            "baseline_rollback_identical": True,
            "compliant_verified": True,
        }

    return summary


def check_policygen_log(lab_dir: Path) -> Dict[str, Any]:
    p = lab_dir / "policy" / "policygen_log.json"
    log = load_json(p)
    assert log["rounds_executed"] == 3, f"expected 3 rounds, got {log['rounds_executed']}"
    assert log["succeeded"] is True
    assert log["final_verification"]["opa_fmt_passed"] is True
    assert log["final_verification"]["opa_check_passed"] is True
    assert log["final_verification"]["opa_test_passed"] is True
    assert log["final_verification"]["pass_count"] == 26
    assert log["final_verification"]["test_count"] == 26
    assert log["rounds"][0]["all_passed"] is False
    assert log["rounds"][1]["all_passed"] is False
    assert log["rounds"][2]["all_passed"] is True
    return {
        "model": log["model"],
        "opa_version": log["opa_version"],
        "rounds_executed": log["rounds_executed"],
        "final_pass_count": log["final_verification"]["pass_count"],
        "final_test_count": log["final_verification"]["test_count"],
    }


def check_audit_outputs(out_dir: Path) -> Dict[str, Any]:
    rep_json = out_dir / "audit" / "audit_report.json"
    rep_md = out_dir / "audit" / "audit_report.md"
    rep = load_json(rep_json)
    assert rep_md.is_file() and rep_md.stat().st_size > 500, "audit_report.md missing or too small"
    assert rep["applied_changes"] is False
    assert rep["total_violations"] == 20
    assert rep["conftest_returncode"] != 0

    per_device = {}
    total_explained = 0
    total_flags = {"OK": 0, "BLOCKED": 0, "SYNTAX_WARNING": 0, "OPERATIONAL_WARNING": 0}
    for dev in rep["devices"]:
        name = dev["device"]
        vc = dev["violation_count"]
        findings = dev.get("findings", [])
        assert len(findings) == vc, f"{name}: explained {len(findings)} != violations {vc}"
        for f in findings:
            assert f.get("explanation", "").strip(), f"{name}: empty explanation"
            assert isinstance(f.get("validated_commands"), list)
        total_explained += len(findings)
        vs = dev.get("validation_summary", {})
        for k in total_flags:
            total_flags[k] += int(vs.get(k, 0))
        per_device[name] = {
            "violations": vc,
            "explained": len(findings),
            "validation_summary": vs,
            "llm_latency_seconds": (dev.get("llm") or {}).get("latency_seconds"),
            "llm_total_tokens": (dev.get("llm") or {}).get("total_tokens"),
        }

    assert total_explained == 20
    return {
        "model": rep["model"],
        "conftest_version": rep["conftest_version"],
        "total_violations": rep["total_violations"],
        "total_explained": total_explained,
        "validation_totals": total_flags,
        "per_device": per_device,
    }


def check_redaction(lab_dir: Path, out_dir: Path, log_file: Path | None) -> Dict[str, Any]:
    env_path = lab_dir / ".env"
    secrets = parse_env_secrets(env_path)
    # Also ensure .env permissions are 600 on POSIX
    env_mode = None
    if env_path.is_file() and os.name == "posix":
        env_mode = oct(env_path.stat().st_mode & 0o777)
        assert env_mode == "0o600", f".env mode must be 0o600, got {env_mode}"

    scan_files: List[Path] = []
    for p in sorted(out_dir.rglob("*")):
        if p.is_file():
            scan_files.append(p)
    if log_file and log_file.is_file() and log_file not in scan_files:
        scan_files.append(log_file)
    # Also scan policy/policygen_log.json
    pgen = lab_dir / "policy" / "policygen_log.json"
    if pgen.is_file():
        scan_files.append(pgen)

    # Disallowed patterns: host-private subnet, Windows user paths, real API keys/URLs
    host_leak_re = re.compile(r"172\.24\.\d+\.\d+|[A-Za-z]:\\Users\\", re.IGNORECASE)

    leaks: List[str] = []
    for path in scan_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, secret_val in secrets:
            if secret_val and secret_val in text:
                leaks.append(f"{path.name}: leaked {label}")
        if host_leak_re.search(text):
            leaks.append(f"{path.name}: matched disallowed host IP or Windows path pattern")

    assert not leaks, f"SECRET/HOST REDACTION FAILURE: {'; '.join(leaks)}"
    return {
        "env_checked": env_path.is_file(),
        "env_mode": env_mode,
        "secret_patterns_checked": len(secrets),
        "files_scanned": len(scan_files),
        "leaks_found": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify OPA/Conftest/Qwen E2E artifacts and redaction.")
    parser.add_argument("--lab-dir", type=Path, default=Path("/home/netops/opa-lab"))
    parser.add_argument("--out-dir", type=Path, default=Path("/home/netops/opa-lab/tests/out"))
    parser.add_argument("--log-file", type=Path, default=None)
    args = parser.parse_args()

    print("=== Running Python E2E Pipeline Verification Suite ===")

    exports_summary = check_live_exports(args.lab_dir, args.out_dir)
    print("[PASS] 1/4 Live export schema v1.0, baseline/compliant/rollback parity verified")

    pgen_summary = check_policygen_log(args.lab_dir)
    print(
        f"[PASS] 2/4 policygen_log.json verified "
        f"(rounds={pgen_summary['rounds_executed']}, opa={pgen_summary['opa_version']}, "
        f"tests={pgen_summary['final_pass_count']}/{pgen_summary['final_test_count']})"
    )

    audit_summary = check_audit_outputs(args.out_dir)
    print(
        f"[PASS] 3/4 Audit report verified "
        f"({audit_summary['total_explained']}/{audit_summary['total_violations']} violations explained, "
        f"flags={audit_summary['validation_totals']})"
    )

    redaction_summary = check_redaction(args.lab_dir, args.out_dir, args.log_file)
    print(
        f"[PASS] 4/4 Secret & host redaction verified "
        f"({redaction_summary['files_scanned']} files scanned, "
        f"{redaction_summary['secret_patterns_checked']} secret patterns checked, 0 leaks)"
    )

    stage_results: List[Dict[str, Any]] = []
    sr_path = args.out_dir / "stage_results.jsonl"
    if sr_path.is_file():
        for line in sr_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                stage_results.append(json.loads(line))

    summary_report = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS",
        "exports": exports_summary,
        "policygen": pgen_summary,
        "audit": audit_summary,
        "redaction": redaction_summary,
        "stages": stage_results,
    }
    summary_path = args.out_dir / "e2e_summary.json"
    summary_path.write_text(json.dumps(summary_report, indent=2) + "\n", encoding="utf-8")
    print(f"[REPORT] Wrote E2E verification summary: {summary_path}")
    print("=== ALL PYTHON VERIFICATION ASSERTIONS PASSED (4/4) ===")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"[FAIL] Assertion failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
