#!/usr/bin/env python3
"""Standalone PA-VM NGFW compatibility adjustments for netbox-panorama-configpump-plugin.

1. Lock query fallback: Panorama accepts `<show><config-locks/>` without `<vsys>`.
   Standalone PAN-OS firewalls require `<vsys>vsys1</vsys>`. We try Panorama
   syntax first and fall back to `<vsys>vsys1</vsys>` on `vsys not provided`.
2. Rule UUID normalization: PAN-OS 11 regenerates random `uuid="..."` attributes
   on security rule `<entry>` elements during partial-load commits. Stripping
   ephemeral `uuid` attributes in `normalize_xml()` eliminates false-positive
   diffs so post-push status reads 0/0/0 In Sync.
"""
import glob
import sys

# 1. Patch panorama.py _locks_exist()
p_matches = glob.glob(
    "/opt/netbox/venv/lib/python*/site-packages/"
    "netbox_panorama_configpump_plugin/device_config_sync_status/panorama.py"
)
if not p_matches:
    sys.exit("panorama.py not found in site-packages")

p_path = p_matches[0]
p_src = open(p_path, encoding="utf-8").read()

p_target = '''            http_status_code, response = self._panorama_get(
                {
                    "type": "op",
                    "cmd": f"<show><{lock_type}-locks></{lock_type}-locks></show>",
                },
            )'''

p_replacement = '''            http_status_code, response = self._panorama_get(
                {
                    "type": "op",
                    "cmd": f"<show><{lock_type}-locks></{lock_type}-locks></show>",
                },
            )
            if isinstance(response, str) and "vsys not provided" in response:
                http_status_code, response = self._panorama_get(
                    {
                        "type": "op",
                        "cmd": f"<show><{lock_type}-locks><vsys>vsys1</vsys></{lock_type}-locks></show>",
                    },
                )'''

if "vsys not provided" not in p_src:
    if p_target not in p_src:
        sys.exit(f"Target snippet not found in {p_path}")
    open(p_path, "w", encoding="utf-8").write(p_src.replace(p_target, p_replacement, 1))
    print("Applied standalone PAN-OS lock-query fallback to:", p_path)

# 2. Patch utils/helpers.py normalize_xml() to ignore ephemeral PAN-OS rule UUIDs
h_matches = glob.glob(
    "/opt/netbox/venv/lib/python*/site-packages/"
    "netbox_panorama_configpump_plugin/utils/helpers.py"
)
if not h_matches:
    sys.exit("utils/helpers.py not found in site-packages")

h_path = h_matches[0]
h_src = open(h_path, encoding="utf-8").read()

h_target = '''        set_empty_elements_to_self_closing(root)

        return etree.tostring(root, pretty_print=True, encoding="unicode"), True'''

h_replacement = '''        set_empty_elements_to_self_closing(root)
        for el in root.iter("entry"):
            el.attrib.pop("uuid", None)

        return etree.tostring(root, pretty_print=True, encoding="unicode"), True'''

if 'el.attrib.pop("uuid", None)' not in h_src:
    if h_target not in h_src:
        sys.exit(f"Target snippet not found in {h_path}")
    open(h_path, "w", encoding="utf-8").write(h_src.replace(h_target, h_replacement, 1))
    print("Applied ephemeral PAN-OS rule UUID normalization to:", h_path)
