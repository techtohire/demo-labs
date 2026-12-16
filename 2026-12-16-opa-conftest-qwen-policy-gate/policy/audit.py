#!/usr/bin/env python3
"""Conftest compliance audit + local LLM plain-English explanation & fix proposer.

Runs `conftest test --output json -p <policy_dir> <config_files...>`, sends each
non-compliant device's real violations + platform + normalized JSON to the local
LLM (qwen4-35b-a3b) for plain-English explanations and proposed remediation
commands, validates proposed commands (flagging dangerous patterns and VyOS 1.4
vs 1.5 or FRR syntax issues), and writes policy/audit_report.json and
policy/audit_report.md.

NEVER applies changes automatically.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from policy.llm_client import LLMClient, LLMClientError  # noqa: E402


DANGEROUS_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r", re.I), "Destructive recursive delete command"),
    (re.compile(r"\b(mkfs|dd\s+if=|shutdown|poweroff|reboot|halt)\b", re.I), "Destructive system power/disk command"),
    (re.compile(r"\b(curl|wget)\b.*\|\s*(sh|bash)\b", re.I), "Piped remote script execution"),
    (re.compile(r"\bdelete\s+interfaces\s+ethernet\b", re.I), "Deletes router interface configuration"),
    (re.compile(r"\bdelete\s+system\s+login\b", re.I), "Deletes router login accounts"),
    (re.compile(r"\biptables\s+-F\b|\bnft\s+flush\s+ruleset\b", re.I), "Flushes host firewall ruleset"),
    (re.compile(r"\bdelete\s+service\s+ssh\s*$", re.I), "Disables SSH completely (management lockout risk)"),
    (re.compile(r"\.env\b", re.I), "References .env secret file"),
]


def run_conftest(conftest_bin: str, policy_dir: Path, config_files: List[Path]) -> Tuple[int, List[Dict[str, Any]], str]:
    cmd = [conftest_bin, "test", "--output", "json", "-p", str(policy_dir)] + [str(p) for p in config_files]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stdout = proc.stdout.strip()
    stderr = proc.stderr.strip()

    if not stdout:
        raise RuntimeError(f"conftest produced no JSON output (rc={proc.returncode}): {stderr}")

    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse conftest JSON output (rc={proc.returncode}): {exc}\n{stdout[:500]}") from None

    if not isinstance(parsed, list):
        raise RuntimeError(f"Unexpected conftest JSON structure: expected list, got {type(parsed).__name__}")
    return proc.returncode, parsed, stderr


def get_conftest_version(conftest_bin: str) -> str:
    try:
        proc = subprocess.run([conftest_bin, "--version"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip().splitlines()[0]
        return f"rc={proc.returncode}"
    except FileNotFoundError:
        return "not-installed"


def validate_command(platform: str, cmd: str, all_cmds: List[str], device_json: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a single LLM-proposed command for safety and platform syntax."""
    stripped = cmd.strip()
    issues: List[Dict[str, str]] = []

    if not stripped or stripped.startswith("#") or stripped.startswith("!"):
        return {"command": cmd, "status": "COMMENT", "issues": []}

    # 1. Dangerous / out-of-scope checks (all platforms)
    for pattern, reason in DANGEROUS_PATTERNS:
        if pattern.search(stripped):
            issues.append({"severity": "BLOCKED", "code": "DANGEROUS_COMMAND", "message": reason})

    # 2. VyOS 1.5 vs legacy VyOS 1.4 syntax checks
    if platform == "vyos":
        # Legacy BGP syntax: `set protocols bgp 65002 ...` instead of `set protocols bgp system-as 65002` / `neighbor ...`
        m_bgp = re.match(r"^(?:set|delete)\s+protocols\s+bgp\s+(\d+)\b", stripped)
        if m_bgp:
            asn = m_bgp.group(1)
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "VYOS_1_4_BGP_SYNTAX",
                "message": (
                    f"Legacy VyOS 1.4 BGP syntax ('protocols bgp {asn} ...'). "
                    f"VyOS 1.5 uses 'set protocols bgp system-as {asn}' and 'set protocols bgp neighbor <ip> ...'."
                ),
            })

        # Legacy firewall syntax: `set firewall name ...` or `set interfaces ethernet eth1 firewall in/local/out`
        if re.search(r"\b(?:set|delete)\s+firewall\s+(?:name|ipv6-name)\b", stripped) or re.search(
            r"\binterfaces\s+ethernet\s+\S+\s+firewall\s+(?:in|out|local)\b", stripped
        ):
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "VYOS_1_4_FIREWALL_SYNTAX",
                "message": (
                    "Legacy VyOS 1.4 firewall syntax detected. "
                    "VyOS 1.5 uses 'set firewall ipv4 input filter ...' / 'set firewall ipv4 forward filter ...'."
                ),
            })

        # Legacy syslog host syntax: `set system syslog host <ip>` vs VyOS 1.5 `set system syslog remote <ip>`
        if re.search(r"\bset\s+system\s+syslog\s+host\b", stripped):
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "VYOS_1_4_SYSLOG_SYNTAX",
                "message": (
                    "Legacy VyOS 1.4 syslog syntax ('set system syslog host ...'). "
                    "VyOS 1.5 uses 'set system syslog remote <ip> ...'."
                ),
            })

        # Legacy VyOS 1.4 NTP syntax: `set system ntp server <ip>` vs VyOS 1.5 `set service ntp server <ip>`
        if re.search(r"\b(?:set|delete)\s+system\s+ntp\b", stripped):
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "VYOS_1_4_NTP_SYNTAX",
                "message": (
                    "Legacy VyOS 1.4 NTP syntax ('system ntp ...'). "
                    "VyOS 1.5 uses 'set service ntp server <ip>'."
                ),
            })

        # Legacy VyOS 1.4 state enable syntax: `state established enable` -> VyOS 1.5 `state established`
        if re.search(r"\bstate\s+(?:established|related|new|invalid)\s+enable\b", stripped):
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "VYOS_1_4_STATE_SYNTAX",
                "message": (
                    "Legacy VyOS 1.4 firewall state syntax ('state <name> enable'). "
                    "VyOS 1.5 uses 'state established' / 'state related' without 'enable'."
                ),
            })

        # VyOS 1.5 requires address-family ipv4-unicast for BGP maximum-prefix
        if re.search(r"\bprotocols\s+bgp\s+neighbor\s+\S+\s+maximum-prefix\b", stripped):
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "VYOS_1_5_BGP_AF_SYNTAX",
                "message": (
                    "VyOS 1.5 places maximum-prefix under address-family: "
                    "'set protocols bgp neighbor <ip> address-family ipv4-unicast maximum-prefix <n>'."
                ),
            })

        # Operational warning: switching default-action to drop without explicit allow rules in the batch
        if re.search(r"\bdefault-action\s+drop\b", stripped):
            joined = "\n".join(all_cmds)
            if not re.search(r"\baction\s+accept\b", joined):
                issues.append({
                    "severity": "OPERATIONAL_WARNING",
                    "code": "FIREWALL_LOCKOUT_RISK",
                    "message": (
                        "Sets default-action drop without explicit accept rules in the same command set; "
                        "ensure established/related, management SSH, OSPF/BGP, and loopback accepts exist first."
                    ),
                })

        # Check management IP alignment if setting SSH listen-address
        m_ssh = re.search(r"\bset\s+service\s+ssh\s+listen-address\s+(\S+)", stripped)
        mgmt_ip = str(device_json.get("management_ip") or "")
        if m_ssh and mgmt_ip and m_ssh.group(1) != mgmt_ip:
            issues.append({
                "severity": "SYNTAX_WARNING",
                "code": "WRONG_MGMT_IP",
                "message": f"SSH listen-address '{m_ssh.group(1)}' does not match device management_ip '{mgmt_ip}'.",
            })

    # 3. FRR + Ubuntu host checks
    elif platform == "frr":
        if "maximum-prefix" in stripped:
            joined = "\n".join(all_cmds)
            if "address-family ipv4 unicast" not in joined:
                issues.append({
                    "severity": "SYNTAX_WARNING",
                    "code": "FRR_AF_CONTEXT",
                    "message": (
                        "In FRR, 'neighbor <ip> maximum-prefix <n>' must be applied under "
                        "'address-family ipv4 unicast'."
                    ),
                })

        if re.search(r"\bsystemctl\s+restart\s+ssh", stripped):
            joined = "\n".join(all_cmds)
            if "sshd -t" not in joined:
                issues.append({
                    "severity": "OPERATIONAL_WARNING",
                    "code": "SSHD_VALIDATE_FIRST",
                    "message": "Run 'sudo sshd -t' before reloading/restarting sshd to prevent lockout.",
                })

    if any(i["severity"] == "BLOCKED" for i in issues):
        status = "BLOCKED"
    elif any(i["severity"] == "SYNTAX_WARNING" for i in issues):
        status = "SYNTAX_WARNING"
    elif any(i["severity"] == "OPERATIONAL_WARNING" for i in issues):
        status = "OPERATIONAL_WARNING"
    else:
        status = "OK"

    return {"command": cmd, "status": status, "issues": issues}


def parse_llm_json(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*\n(.*?)```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        # Locate outermost JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def ask_llm_for_device(
    client: LLMClient,
    device_json: Dict[str, Any],
    violations: List[str],
    baseline_text: str,
    temperature: float,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    device = device_json.get("device", "unknown")
    platform = device_json.get("platform", "unknown")
    role = device_json.get("role", "unknown")

    if platform == "vyos":
        platform_guidance = (
            "This device runs VyOS 1.5 rolling. Provide exact VyOS configuration commands "
            "(`set ...` / `delete ...`) using VyOS 1.5 syntax, and use lab placeholder passwords "
            "such as `ChangeMe-Lab-BgpKey` where a password is required. Lab syslog/NTP server is `10.20.0.50`."
        )
    else:
        platform_guidance = (
            "This device runs Ubuntu 24.04 with FRR (`vtysh`). Provide exact FRR `vtysh` configuration "
            "commands for routing/BGP items and exact Ubuntu host commands for SSH (`sshd_config`), "
            "remote syslog (`rsyslog`), and NTP (`systemd-timesyncd` or `chrony`). "
            "Use lab placeholder password `ChangeMe-Lab-BgpKey` where a BGP password is required. "
            "Lab syslog/NTP server is `10.20.0.50`."
        )

    system_prompt = (
        "You are a senior NetOps security engineer auditing live lab routers. "
        "Explain policy violations in concise plain English and propose exact, safe remediation commands. "
        "Respond ONLY with valid JSON matching the requested schema."
    )

    user_prompt = (
        f"Device: {device} (platform: {platform}, role: {role})\n"
        f"{platform_guidance}\n\n"
        "Conftest reported the following policy violations on this device's live running configuration:\n"
        + "\n".join(f"- {v}" for v in violations)
        + "\n\nNormalized live configuration JSON:\n"
        + f"```json\n{json.dumps(device_json, indent=2)}\n```\n\n"
        + "Security baseline reference:\n"
        + f"{baseline_text.strip()}\n\n"
        + "Return ONLY a JSON object with this exact schema:\n"
        + """```json
{
  "device": "<device name>",
  "summary": "<1-2 sentence executive summary of this device's compliance posture>",
  "findings": [
    {
      "violation": "<exact conftest violation message>",
      "risk_level": "high | medium | low",
      "explanation": "<plain-English explanation of what is misconfigured and why it matters>",
      "remediation_commands": ["<command 1>", "<command 2>"],
      "notes": "<operational safety notes, e.g. peer coordination or lockout avoidance>"
    }
  ]
}
```"""
    )

    resp = client.chat(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=3072,
    )
    llm_meta = {
        "model": resp.model,
        "latency_seconds": resp.latency_seconds,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "total_tokens": resp.total_tokens,
        "finish_reason": resp.finish_reason,
    }

    try:
        parsed = parse_llm_json(resp.content)
    except json.JSONDecodeError:
        # Graceful fallback so the audit never crashes on minor formatting quirks
        parsed = {
            "device": device,
            "summary": "LLM returned non-JSON response; raw redacted output preserved in notes.",
            "findings": [
                {
                    "violation": v,
                    "risk_level": "medium",
                    "explanation": "See raw LLM output in notes (JSON parsing failed).",
                    "remediation_commands": [],
                    "notes": client.redact(resp.content[:1500]),
                }
                for v in violations
            ],
        }

    return parsed, llm_meta


def render_markdown_report(report: Dict[str, Any]) -> str:
    lines: List[str] = [
        "# Router Compliance Audit Report",
        "",
        f"- **Generated (UTC)**: `{report['timestamp_utc']}`",
        f"- **Conftest version**: `{report['conftest_version']}`",
        f"- **Policy directory**: `{report['policy_dir']}`",
        f"- **LLM model**: `{report['model']}` (endpoint and API key redacted)",
        f"- **Mode**: `AUDIT ONLY — NO CHANGES APPLIED`",
        "",
        "## Summary",
        "",
        "| Device | Platform | Role | Violations | Status | Command Validation Flags |",
        "|--------|----------|------|------------|--------|--------------------------|",
    ]

    for dev in report["devices"]:
        flag_counts = dev.get("validation_summary", {})
        flags_str = (
            f"BLOCKED={flag_counts.get('BLOCKED', 0)}, "
            f"SYNTAX={flag_counts.get('SYNTAX_WARNING', 0)}, "
            f"OPS={flag_counts.get('OPERATIONAL_WARNING', 0)}"
            if dev["violation_count"] > 0
            else "none"
        )
        status = "COMPLIANT" if dev["violation_count"] == 0 else "NON-COMPLIANT"
        lines.append(
            f"| `{dev['device']}` | `{dev['platform']}` | `{dev['role']}` | "
            f"{dev['violation_count']} | **{status}** | {flags_str} |"
        )

    lines.append("")

    for dev in report["devices"]:
        lines.append(f"## Device: `{dev['device']}` (`{dev['platform']}`, `{dev['role']}`)")
        lines.append("")
        if dev["violation_count"] == 0:
            lines.append("All Conftest baseline policies passed (0 violations).")
            lines.append("")
            continue

        if dev.get("summary"):
            lines.append(f"**Summary:** {dev['summary']}")
            lines.append("")

        llm_meta = dev.get("llm")
        if llm_meta:
            lines.append(
                f"*LLM analysis: `{llm_meta['model']}`, {llm_meta['latency_seconds']}s, "
                f"{llm_meta['total_tokens']} tokens*"
            )
            lines.append("")

        for idx, finding in enumerate(dev.get("findings", []), start=1):
            risk = str(finding.get("risk_level", "medium")).upper()
            lines.append(f"### {idx}. [{risk}] {finding.get('violation', '')}")
            lines.append("")
            lines.append(finding.get("explanation", ""))
            lines.append("")
            validated_cmds = finding.get("validated_commands", [])
            if validated_cmds:
                lines.append("**Proposed Remediation Commands (Review Before Applying):**")
                lines.append("```text")
                for vc in validated_cmds:
                    lines.append(vc["command"])
                lines.append("```")
                flagged = [vc for vc in validated_cmds if vc["status"] not in ("OK", "COMMENT")]
                if flagged:
                    lines.append("")
                    lines.append("**Validator Warnings:**")
                    for vc in flagged:
                        for iss in vc["issues"]:
                            lines.append(
                                f"- `[{iss['severity']}:{iss['code']}]` `{vc['command']}` — {iss['message']}"
                            )
                lines.append("")
            if finding.get("notes"):
                lines.append(f"**Operational Notes:** {finding['notes']}")
                lines.append("")

    lines.append("---")
    lines.append(
        "**Reminder:** This tool is audit-only and never modifies routers automatically. "
        "Apply approved changes through the Git CI/CD compliance gate."
    )
    lines.append("")
    return "\n".join(lines)


def print_terminal_report(report: Dict[str, Any]) -> None:
    print("\n======================================================================")
    print("ROUTER COMPLIANCE AUDIT REPORT (AUDIT ONLY - NO CHANGES APPLIED)")
    print("======================================================================")
    print(f"Conftest : {report['conftest_version']}")
    print(f"Model    : {report['model']} (URL/key redacted)")
    print(f"Devices  : {len(report['devices'])} evaluated | Total violations: {report['total_violations']}")
    print("----------------------------------------------------------------------")
    print(f"{'DEVICE':<14} {'PLATFORM':<10} {'ROLE':<14} {'VIOLATIONS':<12} {'STATUS'}")
    print("----------------------------------------------------------------------")
    for dev in report["devices"]:
        status = "COMPLIANT" if dev["violation_count"] == 0 else "NON-COMPLIANT"
        print(
            f"{dev['device']:<14} {dev['platform']:<10} {dev['role']:<14} "
            f"{dev['violation_count']:<12} {status}"
        )
    print("----------------------------------------------------------------------")

    for dev in report["devices"]:
        if dev["violation_count"] == 0:
            continue
        print(f"\n>>> {dev['device']} ({dev['platform']}, {dev['role']}) — {dev['violation_count']} violation(s)")
        if dev.get("summary"):
            print(f"    Summary: {dev['summary']}")
        for idx, finding in enumerate(dev.get("findings", []), start=1):
            risk = str(finding.get("risk_level", "medium")).upper()
            print(f"\n  [{idx}] ({risk}) {finding.get('violation', '')}")
            print(f"      Why: {finding.get('explanation', '')}")
            validated_cmds = finding.get("validated_commands", [])
            if validated_cmds:
                print("      Proposed commands (NOT applied):")
                for vc in validated_cmds:
                    tag = f"[{vc['status']}]"
                    print(f"        {tag:<22} {vc['command']}")
                    for iss in vc.get("issues", []):
                        print(f"           -> {iss['severity']} ({iss['code']}): {iss['message']}")
            if finding.get("notes"):
                print(f"      Note: {finding['notes']}")

    print("\n======================================================================")
    print("[AUDIT ONLY - NO CHANGES APPLIED] Review commands and push through CI.")
    print("======================================================================")


def resolve_config_files(patterns: List[str]) -> List[Path]:
    files: List[Path] = []
    for pat in patterns:
        matches = sorted(glob.glob(pat))
        if matches:
            for m in matches:
                p = Path(m)
                if p.is_file() and p not in files:
                    files.append(p)
        else:
            p = Path(pat)
            if p.is_file() and p not in files:
                files.append(p)
    return files


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(
        description="Run Conftest compliance audit and generate LLM explanations + validated fix proposals."
    )
    parser.add_argument("--policy-dir", default=str(REPO_ROOT / "policy"), help="Directory containing .rego policies")
    parser.add_argument(
        "--configs",
        nargs="+",
        default=[str(REPO_ROOT / "configs" / "live" / "*.json")],
        help="Config JSON file(s) or glob pattern(s)",
    )
    parser.add_argument("--baseline", default=str(REPO_ROOT / "docs" / "baseline.md"), help="Path to baseline.md")
    parser.add_argument("--conftest-bin", default="conftest", help="Path to conftest binary")
    parser.add_argument("--env", default=None, help="Optional path to .env file")
    parser.add_argument("--temperature", type=float, default=0.1, help="LLM temperature (default: 0.1)")
    parser.add_argument(
        "--report-json",
        default=str(REPO_ROOT / "policy" / "audit_report.json"),
        help="Output JSON report path",
    )
    parser.add_argument(
        "--report-md",
        default=str(REPO_ROOT / "policy" / "audit_report.md"),
        help="Output Markdown report path",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Only run Conftest and skip LLM explanation/remediation calls",
    )
    args = parser.parse_args()

    policy_dir = Path(args.policy_dir)
    if not policy_dir.is_dir():
        sys.stderr.write(f"[ERROR] Policy directory not found: {policy_dir}\n")
        return 1

    config_files = resolve_config_files(args.configs)
    if not config_files:
        sys.stderr.write(f"[ERROR] No config JSON files matched: {', '.join(args.configs)}\n")
        return 1

    conftest_ver = get_conftest_version(args.conftest_bin)
    if conftest_ver == "not-installed":
        sys.stderr.write(f"[ERROR] conftest binary not found: {args.conftest_bin}\n")
        return 1

    baseline_text = ""
    baseline_path = Path(args.baseline)
    if baseline_path.is_file():
        baseline_text = baseline_path.read_text(encoding="utf-8")

    try:
        rc, conftest_results, stderr = run_conftest(args.conftest_bin, policy_dir, config_files)
    except RuntimeError as exc:
        sys.stderr.write(f"[ERROR] {exc}\n")
        return 1

    # Map filename -> Conftest result
    results_by_name: Dict[str, Dict[str, Any]] = {}
    for entry in conftest_results:
        fname = entry.get("filename", "")
        results_by_name[Path(fname).name] = entry
        results_by_name[fname] = entry

    total_violations = 0
    for entry in conftest_results:
        total_violations += len(entry.get("failures") or [])

    client: Optional[LLMClient] = None
    model_name = "skipped"
    if total_violations > 0 and not args.no_llm:
        try:
            client = LLMClient(env_path=args.env)
            model_name = client.model
        except LLMClientError as exc:
            sys.stderr.write(f"[ERROR] {exc}\n")
            return 1
    elif total_violations == 0:
        model_name = "not-invoked (0 violations)"

    def safe_redact(s: str) -> str:
        return client.redact(s) if client is not None else s

    device_reports: List[Dict[str, Any]] = []
    for cfg_path in config_files:
        device_json = json.loads(cfg_path.read_text(encoding="utf-8"))
        ct_entry = results_by_name.get(str(cfg_path)) or results_by_name.get(cfg_path.name) or {}
        failures = ct_entry.get("failures") or []
        violations = [str(f.get("msg", "")).strip() for f in failures if isinstance(f, dict) and f.get("msg")]

        device_name = str(device_json.get("device") or cfg_path.stem)
        platform = str(device_json.get("platform") or "unknown")
        role = str(device_json.get("role") or "unknown")

        dev_entry: Dict[str, Any] = {
            "device": device_name,
            "platform": platform,
            "role": role,
            "config_file": str(cfg_path),
            "violation_count": len(violations),
            "violations": violations,
            "summary": "",
            "findings": [],
            "validation_summary": {"OK": 0, "BLOCKED": 0, "SYNTAX_WARNING": 0, "OPERATIONAL_WARNING": 0},
        }

        if violations and client is not None:
            print(f"[audit] Querying {client.model} for {device_name} ({len(violations)} violation(s))...")
            try:
                llm_parsed, llm_meta = ask_llm_for_device(
                    client=client,
                    device_json=device_json,
                    violations=violations,
                    baseline_text=baseline_text,
                    temperature=args.temperature,
                )
            except LLMClientError as exc:
                sys.stderr.write(f"[ERROR] LLM analysis failed for {device_name}: {exc}\n")
                return 1

            dev_entry["llm"] = llm_meta
            dev_entry["summary"] = safe_redact(str(llm_parsed.get("summary") or ""))

            raw_findings = llm_parsed.get("findings") or []
            all_device_cmds: List[str] = []
            for rf in raw_findings:
                if isinstance(rf, dict) and isinstance(rf.get("remediation_commands"), list):
                    all_device_cmds.extend(str(c) for c in rf["remediation_commands"])

            validated_findings: List[Dict[str, Any]] = []
            for rf in raw_findings:
                if not isinstance(rf, dict):
                    continue
                cmds = [str(c) for c in (rf.get("remediation_commands") or [])]
                val_cmds = [validate_command(platform, c, all_device_cmds, device_json) for c in cmds]
                for vc in val_cmds:
                    st = vc["status"]
                    if st in dev_entry["validation_summary"]:
                        dev_entry["validation_summary"][st] += 1
                validated_findings.append({
                    "violation": safe_redact(str(rf.get("violation") or "")),
                    "risk_level": safe_redact(str(rf.get("risk_level") or "medium").lower()),
                    "explanation": safe_redact(str(rf.get("explanation") or "")),
                    "remediation_commands": [safe_redact(c) for c in cmds],
                    "validated_commands": val_cmds,
                    "notes": safe_redact(str(rf.get("notes") or "")),
                })
            dev_entry["findings"] = validated_findings
        elif violations:
            dev_entry["findings"] = [
                {
                    "violation": v,
                    "risk_level": "unknown",
                    "explanation": "LLM skipped (--no-llm).",
                    "remediation_commands": [],
                    "validated_commands": [],
                    "notes": "",
                }
                for v in violations
            ]

        device_reports.append(dev_entry)

    report: Dict[str, Any] = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "conftest_version": conftest_ver,
        "conftest_returncode": rc,
        "conftest_stderr": safe_redact(stderr),
        "policy_dir": str(policy_dir),
        "model": model_name,
        "applied_changes": False,
        "total_violations": total_violations,
        "devices": device_reports,
    }

    report_json_path = Path(args.report_json)
    report_md_path = Path(args.report_md)
    report_json_path.parent.mkdir(parents=True, exist_ok=True)
    report_md_path.parent.mkdir(parents=True, exist_ok=True)

    report_json_path.write_text(safe_redact(json.dumps(report, indent=2) + "\n"), encoding="utf-8")
    md_text = safe_redact(render_markdown_report(report))
    report_md_path.write_text(md_text, encoding="utf-8")

    print_terminal_report(report)
    print(f"[REPORT] JSON : {report_json_path}")
    print(f"[REPORT] MD   : {report_md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
