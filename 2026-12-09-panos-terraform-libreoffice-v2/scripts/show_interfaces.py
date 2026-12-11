#!/usr/bin/env python3
"""Print logical interfaces, zones, and hardware link states from fw-edge-01 via PAN-OS XML API."""
import os, ssl, sys, urllib.parse, urllib.request, xml.etree.ElementTree as ET

HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
API_KEY = os.environ.get("PANOS_API_KEY", "")
if not API_KEY:
    print("ERROR: PANOS_API_KEY not set.", file=sys.stderr)
    sys.exit(1)

CTX = ssl._create_unverified_context()

def op(cmd: str) -> ET.Element:
    data = urllib.parse.urlencode({"type": "op", "cmd": cmd, "key": API_KEY}).encode("utf-8")
    req = urllib.request.Request(f"https://{HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=30) as r:
        return ET.fromstring(r.read().decode("utf-8"))

print("=== fw-edge-01 Layer 3 Logical Interfaces & Zones ===")
for e in op("<show><interface>logical</interface></show>").findall(".//ifnet/entry"):
    print(f"  {e.findtext('name'):12s} zone={e.findtext('zone') or '-':8s} ip={e.findtext('ip') or '-'}")

print("\n=== fw-edge-01 Hardware Link States ===")
for e in op("<show><interface>hardware</interface></show>").findall(".//hw/entry"):
    print(f"  {e.findtext('name'):12s} state={e.findtext('state') or '-':6s} mac={e.findtext('mac') or '-'}")
