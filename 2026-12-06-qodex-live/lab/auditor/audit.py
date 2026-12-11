"""Cisco IOS security configuration auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    device: str
    message: str


def _extract_hostname(lines: list[str], fallback: str) -> str:
    for line in lines:
        m = re.match(r"^hostname\s+(\S+)", line)
        if m:
            return m.group(1)
    return fallback


def _parse_vty_blocks(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Return list of (header, body_lines) for each `line vty ...` block."""
    blocks: list[tuple[str, list[str]]] = []
    current_header: str | None = None
    current_body: list[str] = []

    for raw in lines:
        if raw.startswith("line vty "):
            if current_header is not None:
                blocks.append((current_header, current_body))
            current_header = raw.strip()
            current_body = []
        elif current_header is not None:
            if raw.startswith(" ") or raw.startswith("\t"):
                current_body.append(raw.strip())
            else:
                blocks.append((current_header, current_body))
                current_header = None
                current_body = []

    if current_header is not None:
        blocks.append((current_header, current_body))
    return blocks


def audit_config(text: str, fallback_name: str = "unknown") -> list[Finding]:
    """Audit a Cisco IOS configuration string against baseline security rules."""
    lines = [line.rstrip("\r\n") for line in text.splitlines()]
    stripped = [line.strip() for line in lines]
    device = _extract_hostname(stripped, fallback_name)
    findings: list[Finding] = []

    # 1. password-encryption (medium)
    if "service password-encryption" not in stripped or "no service password-encryption" in stripped:
        findings.append(
            Finding(
                rule_id="password-encryption",
                severity="medium",
                device=device,
                message="Missing 'service password-encryption'",
            )
        )

    # 2. http-server-disabled (high)
    has_no_http = "no ip http server" in stripped
    has_http = "ip http server" in stripped
    if has_http or not has_no_http:
        findings.append(
            Finding(
                rule_id="http-server-disabled",
                severity="high",
                device=device,
                message="Unencrypted HTTP server is enabled or not explicitly disabled",
            )
        )

    # 3. ssh-v2 (high)
    if "ip ssh version 2" not in stripped:
        findings.append(
            Finding(
                rule_id="ssh-v2",
                severity="high",
                device=device,
                message="SSH version 2 is not enforced ('ip ssh version 2' missing)",
            )
        )

    # 4. vty-ssh-only (high)
    vty_blocks = _parse_vty_blocks(lines)
    vty_noncompliant = False
    for _header, body in vty_blocks:
        transport_lines = [b for b in body if b.startswith("transport input ")]
        if not transport_lines or any(b != "transport input ssh" for b in transport_lines):
            vty_noncompliant = True
            break
    if vty_noncompliant:
        findings.append(
            Finding(
                rule_id="vty-ssh-only",
                severity="high",
                device=device,
                message="One or more VTY lines allow Telnet or do not restrict transport input to SSH",
            )
        )

    # 5. ntp-configured (medium)
    if not any(re.match(r"^ntp server\s+\S+", line) for line in stripped):
        findings.append(
            Finding(
                rule_id="ntp-configured",
                severity="medium",
                device=device,
                message="No NTP server configured",
            )
        )

    # 6. logging-configured (medium)
    if not any(re.match(r"^logging host\s+\S+", line) for line in stripped):
        findings.append(
            Finding(
                rule_id="logging-configured",
                severity="medium",
                device=device,
                message="No remote syslog host configured",
            )
        )

    # 7. no-snmpv2c-community (high) — TODO: implement check here

    return findings


def audit_file(path: Path) -> list[Finding]:
    return audit_config(path.read_text(encoding="utf-8"), fallback_name=path.stem)


def audit_directory(directory: Path) -> dict[str, list[Finding]]:
    results: dict[str, list[Finding]] = {}
    for cfg in sorted(directory.glob("*.cfg")):
        results[cfg.name] = audit_file(cfg)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Cisco IOS .cfg files for baseline security controls.")
    parser.add_argument("target", type=Path, help="Path to a .cfg file or directory of .cfg files")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON summary")
    args = parser.parse_args(argv)

    if args.target.is_dir():
        results = audit_directory(args.target)
    elif args.target.is_file():
        results = {args.target.name: audit_file(args.target)}
    else:
        print(f"Error: target not found: {args.target}", file=sys.stderr)
        return 2

    total = sum(len(f) for f in results.values())
    if args.as_json:
        payload = {
            "devices": len(results),
            "total_findings": total,
            "results": {name: [asdict(f) for f in findings] for name, findings in results.items()},
        }
        print(json.dumps(payload, indent=2))
    else:
        for name, findings in results.items():
            status = "PASS" if not findings else f"FAIL ({len(findings)} findings)"
            print(f"{name}: {status}")
            for f in findings:
                print(f"  - [{f.severity.upper()}] {f.rule_id}: {f.message}")
        print(f"Total: {total} findings across {len(results)} device(s)")

    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
