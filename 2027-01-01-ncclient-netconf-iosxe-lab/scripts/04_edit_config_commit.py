#!/usr/bin/env python3
"""Step 4: Push a transactional config change with <edit-config> + <commit>."""
import os
from ncclient import manager

HOST = os.getenv("IOSXE_HOST", "10.190.0.11")
USER = os.getenv("IOSXE_USER", "netops")
PASS = os.getenv("IOSXE_PASS", "NetconfLab2027!")

CONFIG_PAYLOAD = """
<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
    <interface>
      <GigabitEthernet>
        <name>2</name>
        <description>UPLINK-MANAGED-BY-NCCLIENT</description>
      </GigabitEthernet>
      <Loopback>
        <name>100</name>
        <description>NETCONF-MANAGED-LOOPBACK</description>
        <ip>
          <address>
            <primary>
              <address>10.100.100.1</address>
              <mask>255.255.255.255</mask>
            </primary>
          </address>
        </ip>
      </Loopback>
    </interface>
    <ip>
      <route>
        <ip-route-interface-forwarding-list>
          <prefix>198.51.100.0</prefix>
          <mask>255.255.255.0</mask>
          <fwd-list>
            <fwd>Loopback100</fwd>
          </fwd-list>
        </ip-route-interface-forwarding-list>
      </route>
    </ip>
  </native>
</config>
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
        has_candidate = any(":candidate:" in c for c in m.server_capabilities)
        if has_candidate:
            print("Target datastore: candidate (transactional lock -> edit-config -> validate -> commit)")
            with m.locked("candidate"):
                r_edit = m.edit_config(target="candidate", config=CONFIG_PAYLOAD)
                print("1) <edit-config target='candidate'> reply:", r_edit.xml.strip())
                r_val = m.validate("candidate")
                print("2) <validate source='candidate'>    reply:", r_val.xml.strip())
                r_com = m.commit()
                print("3) <commit/>                        reply:", r_com.xml.strip())
        else:
            print("Target datastore: running (writable-running edit-config)")
            with m.locked("running"):
                r_edit = m.edit_config(target="running", config=CONFIG_PAYLOAD)
                print("1) <edit-config target='running'> reply:", r_edit.xml.strip())
        r_save = m.save_config()
        print("4) <save-config/> (Cisco IOS XE)    reply:", r_save.xml.strip())


if __name__ == "__main__":
    main()
