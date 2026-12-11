#!/usr/bin/env python3
"""Live PAN-OS XML API probe demonstrating Panorama vs standalone PA-VM lock-query syntax."""
import os
import ssl
import urllib.parse
import urllib.request

HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
API_KEY = os.environ["PANOS_API_KEY"]
CTX = ssl._create_unverified_context()


def op(cmd_xml: str) -> str:
    qs = urllib.parse.urlencode({"type": "op", "cmd": cmd_xml, "key": API_KEY})
    with urllib.request.urlopen(f"https://{HOST}/api/?{qs}", context=CTX, timeout=15) as r:
        return r.read().decode("utf-8").strip()


print("1) Panorama-style query (no <vsys>):")
cmd1 = "<show><config-locks></config-locks></show>"
print("   CMD :", cmd1)
print("   RESP:", op(cmd1))
print()
print("2) Standalone PA-VM query (with <vsys>vsys1</vsys>):")
cmd2 = "<show><config-locks><vsys>vsys1</vsys></config-locks></show>"
print("   CMD :", cmd2)
print("   RESP:", op(cmd2))
