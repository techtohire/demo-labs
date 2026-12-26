#!/usr/bin/env python3
import os
import re
import json
import subprocess
from yangson import DataModel
from yangson.enumerations import ContentType

MODELS_DIR = "/opt/openconfig/models"
DEV_MODULE = os.path.join(MODELS_DIR, "corp-ceos-interfaces-deviations.yang")
OC_IF = os.path.join(MODELS_DIR, "openconfig-interfaces.yang")


def detect_rev(mod_name):
    p = os.path.join(MODELS_DIR, f"{mod_name}.yang")
    txt = open(p).read()
    m = re.search(r'revision\s+"?(\d{4}-\d{2}-\d{2})"?', txt)
    return m.group(1) if m else "2026-01-01"


def build_yang_library():
    mods = [
        ("openconfig-interfaces", "http://openconfig.net/yang/interfaces", "implement"),
        ("corp-ceos-interfaces-deviations", "http://corp.internal/yang/ceos-interfaces-deviations", "import"),
        ("openconfig-extensions", "http://openconfig.net/yang/openconfig-ext", "import"),
        ("openconfig-types", "http://openconfig.net/yang/openconfig-types", "import"),
        ("openconfig-yang-types", "http://openconfig.net/yang/types/yang", "import"),
        ("openconfig-inet-types", "http://openconfig.net/yang/types/inet", "import"),
        ("openconfig-transport-types", "http://openconfig.net/yang/transport-types", "import"),
        ("openconfig-platform-types", "http://openconfig.net/yang/platform-types", "import"),
        ("ietf-interfaces", "urn:ietf:params:xml:ns:yang:ietf-interfaces", "import"),
        ("ietf-yang-types", "urn:ietf:params:xml:ns:yang:ietf-yang-types", "import"),
        ("ietf-inet-types", "urn:ietf:params:xml:ns:yang:ietf-inet-types", "import"),
        ("iana-if-type", "urn:ietf:params:xml:ns:yang:iana-if-type", "implement"),
    ]
    entries = []
    for name, ns, conf in mods:
        e = {"name": name, "revision": detect_rev(name), "namespace": ns, "conformance-type": conf}
        if name == "openconfig-interfaces":
            e["deviation"] = [{"name": "corp-ceos-interfaces-deviations", "revision": detect_rev("corp-ceos-interfaces-deviations")}]
        entries.append(e)
    return {"ietf-yang-library:modules-state": {"module-set-id": "oc-gns3-lab", "module": entries}}


def main():
    pyang_bin = "/opt/oc-venv/bin/pyang"
    base_tree = subprocess.run(
        [pyang_bin, "-p", MODELS_DIR, "-f", "tree", "--tree-depth", "4", OC_IF],
        capture_output=True, text=True, check=True,
    ).stdout
    dev_tree = subprocess.run(
        [pyang_bin, "-p", MODELS_DIR, "-f", "tree", "--tree-depth", "4", "--deviation-module", DEV_MODULE, OC_IF],
        capture_output=True, text=True, check=True,
    ).stdout

    dm = DataModel(json.dumps(build_yang_library()), [MODELS_DIR])
    payloads = {
        "valid_config": {
            "openconfig-interfaces:interfaces": {
                "interface": [{
                    "name": "Ethernet1",
                    "config": {
                        "name": "Ethernet1",
                        "type": "iana-if-type:ethernetCsmacd",
                        "mtu": 1500,
                        "description": "OPENCONFIG-YANG-VERIFIED-UPLINK-TO-SRL1",
                        "enabled": True,
                    },
                }]
            }
        },
        "readonly_state_write": {
            "openconfig-interfaces:interfaces": {
                "interface": [{
                    "name": "Ethernet1",
                    "config": {"name": "Ethernet1", "type": "iana-if-type:ethernetCsmacd"},
                    "state": {"oper-status": "UP"},
                }]
            }
        },
        "invalid_uint16_mtu": {
            "openconfig-interfaces:interfaces": {
                "interface": [{
                    "name": "Ethernet1",
                    "config": {"name": "Ethernet1", "type": "iana-if-type:ethernetCsmacd", "mtu": 70000},
                }]
            }
        },
        "unknown_vendor_leaf": {
            "openconfig-interfaces:interfaces": {
                "interface": [{
                    "name": "Ethernet1",
                    "config": {"name": "Ethernet1", "type": "iana-if-type:ethernetCsmacd", "bogus-cli-knob": True},
                }]
            }
        },
    }
    validation = {}
    for k, raw in payloads.items():
        try:
            inst = dm.from_raw(raw)
            inst.validate(ctype=ContentType.config)
            validation[k] = {"valid": True, "error": ""}
        except Exception as e:
            validation[k] = {"valid": False, "error": f"{type(e).__name__}: {e}"}

    out = {
        "pyang": {
            "base_has_rw_config": "+--rw config" in base_tree,
            "base_has_ro_state": "+--ro state" in base_tree,
            "base_has_loopback_mode": "loopback-mode?" in base_tree,
            "deviated_config_loopback_removed": "+--rw loopback-mode?" not in dev_tree,
            "base_tree_excerpt": "\n".join(base_tree.splitlines()[:30]),
            "deviated_tree_excerpt": "\n".join(dev_tree.splitlines()[:30]),
        },
        "yangson": validation,
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
