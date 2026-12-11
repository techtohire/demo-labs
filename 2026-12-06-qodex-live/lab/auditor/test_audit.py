"""Unit tests for the Cisco IOS security configuration auditor."""

from __future__ import annotations

import os
from pathlib import Path
import unittest

from auditor.audit import audit_config, audit_directory, audit_file

TESTDATA_DIR = Path(os.environ.get("TESTDATA_DIR", Path(__file__).resolve().parent.parent / "testdata"))


class TestCiscoIosAuditor(unittest.TestCase):
    def test_core_sw_01_compliant(self) -> None:
        findings = audit_file(TESTDATA_DIR / "core-sw-01.cfg")
        self.assertEqual(findings, [])

    def test_edge_rtr_01_findings(self) -> None:
        findings = audit_file(TESTDATA_DIR / "edge-rtr-01.cfg")
        rule_ids = {f.rule_id for f in findings}
        self.assertEqual(
            rule_ids,
            {
                "password-encryption",
                "http-server-disabled",
                "ssh-v2",
                "vty-ssh-only",
                "no-snmpv2c-community",
            },
        )
        self.assertEqual(len(findings), 5)

    def test_branch_rtr_02_findings(self) -> None:
        findings = audit_file(TESTDATA_DIR / "branch-rtr-02.cfg")
        rule_ids = {f.rule_id for f in findings}
        self.assertEqual(
            rule_ids,
            {
                "vty-ssh-only",
                "ntp-configured",
                "logging-configured",
                "no-snmpv2c-community",
            },
        )
        self.assertEqual(len(findings), 4)

    def test_directory_totals(self) -> None:
        results = audit_directory(TESTDATA_DIR)
        self.assertEqual(len(results), 3)
        total = sum(len(v) for v in results.values())
        self.assertEqual(total, 9)

    def test_snmpv2c_rule_details(self) -> None:
        bad_cfg = "\n".join(
            [
                "hostname test-rtr",
                "service password-encryption",
                "no ip http server",
                "ip ssh version 2",
                "ntp server 192.0.2.10",
                "logging host 192.0.2.20",
                "snmp-server community DEMO-RO RO",
                "line vty 0 4",
                " transport input ssh",
            ]
        )
        findings = audit_config(bad_cfg)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "no-snmpv2c-community")
        self.assertEqual(findings[0].severity, "high")

    def test_snmpv3_is_allowed(self) -> None:
        good_cfg = "\n".join(
            [
                "hostname test-sw",
                "service password-encryption",
                "no ip http server",
                "ip ssh version 2",
                "ntp server 192.0.2.10",
                "logging host 192.0.2.20",
                "snmp-server group NETOPS-RO v3 priv",
                "line vty 0 4",
                " transport input ssh",
            ]
        )
        self.assertEqual(audit_config(good_cfg), [])


if __name__ == "__main__":
    unittest.main()
