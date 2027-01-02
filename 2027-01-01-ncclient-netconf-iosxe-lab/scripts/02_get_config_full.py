#!/usr/bin/env python3
"""Step 2: Pull the full running datastore as structured XML via <get-config>."""
import os
import xml.dom.minidom
from ncclient import manager

HOST = os.getenv("IOSXE_HOST", "10.190.0.11")
USER = os.getenv("IOSXE_USER", "netops")
PASS = os.getenv("IOSXE_PASS", "NetconfLab2027!")


def main():
    with manager.connect(
        host=HOST,
        port=830,
        username=USER,
        password=PASS,
        hostkey_verify=False,
        device_params={"name": "iosxe"},
        allow_agent=False,
        look_for_keys=False,
        timeout=30,
    ) as m:
        reply = m.get_config(source="running")
        pretty = xml.dom.minidom.parseString(reply.xml).toprettyxml(indent="  ")
        lines = [ln for ln in pretty.splitlines() if ln.strip()]
        print(f"Full <get-config source='running'>: {len(lines)} XML lines ({len(reply.xml)} bytes)")
        print("\n--- First 24 XML lines ---")
        for ln in lines[:24]:
            print(ln)


if __name__ == "__main__":
    main()
