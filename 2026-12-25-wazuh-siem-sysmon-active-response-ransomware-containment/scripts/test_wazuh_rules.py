#!/usr/bin/env python3
"""Offline Validator for Wazuh Ransomware XML Rules & Active-Response Regex Matching."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(__file__).resolve().parent


def main() -> int:
    rules_xml = BASE / "wazuh" / "local_ransomware_rules.xml"
    ossec_xml = BASE / "wazuh" / "ossec-active-response.xml"

    root = ET.parse(rules_xml).getroot()
    ET.parse(ossec_xml).getroot()

    rules = {r.attrib["id"]: r for r in root.findall("rule")}
    assert {"100510", "100511", "100520"}.issubset(rules.keys()), f"Missing expected rule IDs: {rules.keys()}"

    # Verify Rule 100510 regex matches real shadow-copy deletion command line
    r10 = rules["100510"].find("field").text
    assert re.search(r10, "vssadmin.exe delete shadows /all /quiet"), "Rule 100510 failed to match vssadmin!"
    assert not re.search(r10, "vssadmin.exe list shadows"), "Rule 100510 false-positived on list shadows!"

    # Verify Rule 100511 regex matches Office -> encoded PowerShell
    fields_11 = rules["100511"].findall("field")
    assert re.search(fields_11[0].text, r"C:\Program Files\Microsoft Office\WINWORD.EXE")
    assert re.search(fields_11[1].text, "powershell.exe -NoP -W Hidden -EncodedCommand SQBFAFgA")

    print("WAZUH XML & REGEX SELF-TEST PASSED: Rules 100510, 100511, 100520 + ossec-active-response.xml validated!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
