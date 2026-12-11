#!/usr/bin/env python3
"""Build the completed multi-tab change-request workbooks from the live brownfield inventory:
  - firewall_inventory_updated.ods : approved new addresses, groups, services, service group, and 7 rules
  - firewall_inventory_bad.ods     : same plus unsafe CHG-1099 (untrust -> trust, any/any allow)
"""
from __future__ import annotations

import copy
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import panos_to_ods as p2o

NEW_ADDRESSES = [
    ["net-203-0-113-0-24", "203.0.113.0/24", "new", "External untrust RFC 5737 subnet"],
    ["net-192-0-2-128-25", "192.0.2.128/25", "new", "Internal trust corporate subnet"],
]

NEW_ADDRESS_GROUPS = [
    ["grp-trust-workstations", "legacy-corp-desktop-01,net-192-0-2-128-25", "new", "Trust desktop and workstation range"],
    ["grp-untrust-nets", "legacy-ext-client-01,net-203-0-113-0-24", "new", "External untrust lab networks"],
]

NEW_SERVICES = [
    ["svc-tcp-8080", "tcp", "8080", "new", "DMZ internal admin port TCP/8080"],
    ["svc-udp-53", "udp", "53", "new", "DNS lookup service UDP/53"],
    ["svc-tcp-23", "tcp", "23", "new", "Legacy cleartext Telnet TCP/23"],
]

NEW_SERVICE_GROUPS = [
    ["grp-blocked-legacy", "svc-tcp-23", "new", "Blocked legacy cleartext protocols"],
]

NEW_RULES = [
    [
        "CHG-1041", "inbound-ext-to-dmz-web", "untrust", "dmz",
        "legacy-ext-client-01", "grp-dmz-web-servers", "any", "grp-web-ports",
        "allow", "new", "Inbound HTTP/HTTPS from ext-client-01 to DMZ web group",
    ],
    [
        "CHG-1042", "deny-ext-to-dmz-admin", "untrust", "dmz",
        "net-203-0-113-0-24", "grp-dmz-web-servers", "any", "svc-tcp-8080",
        "deny", "new", "Block untrust access to DMZ admin port 8080",
    ],
    [
        "CHG-1043", "internal-trust-to-dmz-web", "trust", "dmz",
        "legacy-corp-desktop-01", "grp-dmz-web-servers", "any", "grp-web-ports",
        "allow", "new", "Internal corp desktop access to DMZ web server group",
    ],
    [
        "CHG-1044", "outbound-trust-to-untrust-web", "trust", "untrust",
        "legacy-corp-desktop-01", "legacy-ext-client-01", "any", "grp-web-ports",
        "allow", "new", "Corp desktop outbound HTTP/HTTPS web access",
    ],
    [
        "CHG-1045", "outbound-trust-to-untrust-dns", "trust", "untrust",
        "legacy-corp-desktop-01", "legacy-dns-resolver", "any", "svc-udp-53",
        "allow", "new", "Corp desktop outbound DNS queries to lab resolver",
    ],
    [
        "CHG-1046", "deny-trust-telnet-outbound", "trust", "untrust",
        "grp-trust-workstations", "grp-untrust-nets", "any", "grp-blocked-legacy",
        "deny", "new", "Explicitly block legacy cleartext Telnet outbound",
    ],
]

BAD_RULE = [
    "CHG-1099", "temp-allow-any-any", "untrust", "trust",
    "any", "any", "any", "any",
    "allow", "new", "Unsafe troubleshooting shortcut from untrust to trust",
]


def main() -> None:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "sheets"
    base = p2o.fetch_panos_inventory()

    upd = copy.deepcopy(base)
    upd["addresses"].extend(NEW_ADDRESSES)
    upd["address_groups"].extend(NEW_ADDRESS_GROUPS)
    upd["services"].extend(NEW_SERVICES)
    upd["service_groups"].extend(NEW_SERVICE_GROUPS)
    upd["rules"].extend(NEW_RULES)

    good_path = os.path.join(out_dir, "firewall_inventory_updated.ods")
    p2o.write_multitab_ods(good_path, upd)
    print(f"Wrote approved multi-tab workbook -> {good_path} ({len(upd['rules'])} total rules)")

    bad = copy.deepcopy(upd)
    bad["rules"].append(BAD_RULE)
    bad_path = os.path.join(out_dir, "firewall_inventory_bad.ods")
    p2o.write_multitab_ods(bad_path, bad)
    print(f"Wrote guardrail-test multi-tab workbook -> {bad_path} ({len(bad['rules'])} total rules)")


if __name__ == "__main__":
    main()
