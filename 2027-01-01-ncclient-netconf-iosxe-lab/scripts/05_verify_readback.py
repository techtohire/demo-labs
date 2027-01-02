#!/usr/bin/env python3
"""Step 5: Verify committed state via filtered NETCONF <get-config> readback."""
import os
import xml.dom.minidom
from ncclient import manager

HOST = os.getenv("IOSXE_HOST", "10.190.0.11")
USER = os.getenv("IOSXE_USER", "netops")
PASS = os.getenv("IOSXE_PASS", "NetconfLab2027!")

VERIFY_FILTER = """
<native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
  <interface>
    <GigabitEthernet>
      <name>2</name>
    </GigabitEthernet>
    <Loopback>
      <name>100</name>
    </Loopback>
  </interface>
  <ip>
    <route/>
  </ip>
</native>
"""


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
        reply = m.get_config(source="running", filter=("subtree", VERIFY_FILTER))
        pretty = xml.dom.minidom.parseString(reply.xml).toprettyxml(indent="  ")
        lines = [ln for ln in pretty.splitlines() if ln.strip()]
        print(f"NETCONF <get-config> verification readback ({len(lines)} lines):\n")
        for ln in lines:
            print(ln)


if __name__ == "__main__":
    main()
