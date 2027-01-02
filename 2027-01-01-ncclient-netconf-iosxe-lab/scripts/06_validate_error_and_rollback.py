#!/usr/bin/env python3
"""Step 6: Show YANG validation rejecting a bad edit safely, then roll back cleanly."""
import os
import sys
from ncclient import manager
from ncclient.operations import RPCError

HOST = os.getenv("IOSXE_HOST", "10.190.0.11")
USER = os.getenv("IOSXE_USER", "netops")
PASS = os.getenv("IOSXE_PASS", "NetconfLab2027!")

BAD_PAYLOAD = """
<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
    <interface>
      <Loopback>
        <name>999</name>
        <ip>
          <address>
            <primary>
              <address>999.0.0.1</address>
              <mask>255.255.255.255</mask>
            </primary>
          </address>
        </ip>
      </Loopback>
    </interface>
  </native>
</config>
"""

ROLLBACK_PAYLOAD = """
<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"
        xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
  <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
    <interface>
      <GigabitEthernet>
        <name>2</name>
        <description>PRE-NETCONF-UPLINK</description>
      </GigabitEthernet>
      <Loopback nc:operation="delete">
        <name>100</name>
      </Loopback>
    </interface>
    <ip>
      <route>
        <ip-route-interface-forwarding-list nc:operation="delete">
          <prefix>198.51.100.0</prefix>
          <mask>255.255.255.0</mask>
        </ip-route-interface-forwarding-list>
      </route>
    </ip>
  </native>
</config>
"""


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "validate-fail"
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
        has_candidate = any(":candidate:" in c for c in m.server_capabilities)
        target = "candidate" if has_candidate else "running"

        if mode == "validate-fail":
            print(f"Testing invalid IPv4 '999.0.0.1' against '{target}' datastore...")
            with m.locked(target):
                try:
                    m.edit_config(target=target, config=BAD_PAYLOAD)
                    if has_candidate:
                        m.validate("candidate")
                except RPCError as err:
                    print(f"REJECTED by YANG schema! type={err.type} tag={err.tag}")
                    print(f"Message: {err.message.strip()}")
                    if has_candidate:
                        m.discard_changes()
                        print("Called <discard-changes/> — running datastore untouched!")
        elif mode == "rollback":
            print(f"Rolling back Loopback100, static route, and Gi2 description via '{target}'...")
            with m.locked(target):
                r_del = m.edit_config(target=target, config=ROLLBACK_PAYLOAD)
                print("1) <edit-config operation='delete'> reply:", r_del.xml.strip())
                if has_candidate:
                    r_com = m.commit()
                    print("2) <commit/>                        reply:", r_com.xml.strip())
            r_save = m.save_config()
            print("3) <save-config/>                   reply:", r_save.xml.strip())


if __name__ == "__main__":
    main()
