#!/usr/bin/env python3
"""PAN-OS operational helper:
  commit           - Commit candidate config on fw-edge-01 and wait for completion
  show-rules       - Print active running security policy rules
  policy-test      - Run PAN-OS `test security-policy-match` for inbound, internal, and outbound flows
  inject-drift     - Simulate an out-of-band manual change on fw-edge-01 (disables deny-trust-telnet-outbound
                     and adds an unauthorized manual change description) so Terraform detects & fixes drift
"""
from __future__ import annotations

import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
API_KEY = os.environ.get("PANOS_API_KEY", "")
CTX = ssl._create_unverified_context()


def xml_api(params: dict[str, str]) -> ET.Element:
    p = dict(params)
    p["key"] = API_KEY
    data = urllib.parse.urlencode(p).encode("utf-8")
    req = urllib.request.Request(f"https://{HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    root = ET.fromstring(raw)
    if root.attrib.get("status") != "success":
        raise RuntimeError(f"PAN-OS API error: {raw[:600]}")
    return root


def do_commit() -> None:
    res = xml_api({"type": "commit", "cmd": "<commit></commit>"})
    job = res.findtext(".//job")
    if not job:
        msg = " ".join("".join(res.itertext()).split())
        print(f"PAN-OS commit: {msg}")
        return
    print(f"PAN-OS commit job {job} started...")
    for _ in range(90):
        st = xml_api({"type": "op", "cmd": f"<show><jobs><id>{job}</id></jobs></show>"})
        status = st.findtext(".//job/status") or ""
        result = st.findtext(".//job/result") or ""
        if status == "FIN":
            print(f"PAN-OS commit job {job} finished: result={result}")
            if result != "OK":
                raise RuntimeError(ET.tostring(st, encoding="unicode"))
            return
        time.sleep(2.5)
    raise RuntimeError(f"Commit job {job} timed out")


def do_show_rules() -> None:
    res = xml_api(
        {
            "type": "config",
            "action": "get",
            "xpath": "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']/rulebase/security/rules",
        }
    )
    entries = res.findall(".//rules/entry")
    print(f"Active security policy rules on fw-edge-01 ({len(entries)} total):")
    print(f"  {'#':<3} {'Rule Name':<32} {'From->To':<18} {'Action':<7} {'Disabled':<8}")
    print("  " + "-" * 72)
    for idx, e in enumerate(entries, start=1):
        name = e.attrib.get("name", "")
        frm = ",".join(m.text or "" for m in e.findall("./from/member"))
        to = ",".join(m.text or "" for m in e.findall("./to/member"))
        act = e.findtext("./action") or ""
        dis = e.findtext("./disabled") or "no"
        print(f"  {idx:<3} {name:<32} {frm + '->' + to:<18} {act:<7} {dis:<8}")


def do_policy_test() -> None:
    cases = [
        ("Inbound ext -> dmz-web HTTP:80", "untrust", "dmz", "203.0.113.10", "198.51.100.20", "6", "80"),
        ("Inbound ext -> dmz-web HTTPS:443", "untrust", "dmz", "203.0.113.10", "198.51.100.20", "6", "443"),
        ("Inbound ext -> dmz-web Admin:8080", "untrust", "dmz", "203.0.113.10", "198.51.100.20", "6", "8080"),
        ("Internal desktop -> dmz-web HTTPS:443", "trust", "dmz", "192.0.2.140", "198.51.100.20", "6", "443"),
        ("Outbound desktop -> ext HTTP:80", "trust", "untrust", "192.0.2.140", "203.0.113.10", "6", "80"),
        ("Outbound desktop -> DNS UDP:53", "trust", "untrust", "192.0.2.140", "203.0.113.53", "17", "53"),
        ("Outbound desktop -> Telnet TCP:23", "trust", "untrust", "192.0.2.140", "203.0.113.10", "6", "23"),
    ]
    print("PAN-OS live policy evaluation (`test security-policy-match`):")
    for label, frm, to, src, dst, proto, port in cases:
        cmd = (
            f"<test><security-policy-match>"
            f"<from>{frm}</from><to>{to}</to>"
            f"<source>{src}</source><destination>{dst}</destination>"
            f"<protocol>{proto}</protocol><destination-port>{port}</destination-port>"
            f"</security-policy-match></test>"
        )
        res = xml_api({"type": "op", "cmd": cmd})
        text = " ".join("".join(res.itertext()).split())
        rule = "NO_MATCH"
        action = "implicit-deny"
        for line in ("".join(res.itertext())).splitlines():
            if "action:" in line:
                action = line.split("action:")[-1].strip().rstrip(";")
            if "{" in line and not line.strip().startswith("{"):
                rule = line.split("{")[0].strip().strip('"')
        # Parse XML entry name if present
        entry = res.find(".//rules/entry")
        if entry is not None:
            rule = entry.attrib.get("name", rule)
            if entry.findtext("action"):
                action = entry.findtext("action")
        print(f"  {label:<38} => rule={rule:<31} action={action}")


def do_inject_drift() -> None:
    print("Simulating unauthorized out-of-band edit on fw-edge-01...")
    print("  Changing 'deny-trust-telnet-outbound' action from 'deny' -> 'allow' directly on firewall!")
    xml_api(
        {
            "type": "config",
            "action": "edit",
            "xpath": (
                "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"
                "/rulebase/security/rules/entry[@name='deny-trust-telnet-outbound']/action"
            ),
            "element": "<action>allow</action>",
        }
    )
    do_commit()
    print("Out-of-band drift committed to running config.")


def main() -> None:
    if not API_KEY:
        print("ERROR: PANOS_API_KEY not set.", file=sys.stderr)
        sys.exit(1)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show-rules"
    if cmd == "commit":
        do_commit()
    elif cmd == "show-rules":
        do_show_rules()
    elif cmd == "policy-test":
        do_policy_test()
    elif cmd == "inject-drift":
        do_inject_drift()
    else:
        print(f"Unknown command: {cmd}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
