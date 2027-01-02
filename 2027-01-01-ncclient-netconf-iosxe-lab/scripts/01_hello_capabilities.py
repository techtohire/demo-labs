#!/usr/bin/env python3
"""Step 1: Connect over NETCONF (TCP 830) and inspect server <hello> capabilities."""
import os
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
        caps = [c.strip() for c in m.server_capabilities if c.strip()]
        print(f"Connected to {HOST}:830 | session-id={m.session_id}")
        print(f"Total advertised capabilities: {len(caps)}")
        print("\n--- RFC 6241 Protocol & Datastore Capabilities ---")
        for c in caps:
            if "urn:ietf:params:netconf:base:" in c or "urn:ietf:params:netconf:capability:" in c:
                short = c.split("?")[0]
                print(f"  {short}")
        print("\n--- Selected YANG Data Models ---")
        for key in ("Cisco-IOS-XE-native", "ietf-interfaces", "ietf-ip", "ietf-routing"):
            for c in caps:
                if key in c:
                    print(f"  {c[:104]}")
                    break


if __name__ == "__main__":
    main()
