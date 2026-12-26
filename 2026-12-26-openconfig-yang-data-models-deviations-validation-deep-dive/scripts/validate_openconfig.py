#!/usr/bin/env python3
"""OpenConfig YANG Pattern, RFC 7951 JSON_IETF & Vendor Deviation Validator.

Verifies:
  1. OpenConfig twin `config/` + `state/` (`config false`) YANG module structure
  2. RFC 7951 module-qualified JSON_IETF payload compliance
  3. Read-only `state/` write protection (rejects accidental config writes to state/)
  4. Vendor YANG deviation enforcement (e.g., platform MTU cap 9000 vs canonical 9216)
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


def audit_yang_patterns(yang_dir: Path) -> List[str]:
    errs: List[str] = []
    demo = (yang_dir / "openconfig-interface-demo.yang").read_text(encoding="utf-8")
    dev = (yang_dir / "vendor-deviation-example.yang").read_text(encoding="utf-8")

    if 'yang-version "1.1";' not in demo:
        errs.append("Missing YANG 1.1 declaration")
    if "container config {" not in demo or "container state {" not in demo or "config false;" not in demo:
        errs.append("Missing OpenConfig twin config/ + state/ (config false) pattern")
    if "uses interface-common-config;" not in demo:
        errs.append("Must reuse shared grouping across both config/ and state/")
    if "deviation " not in dev or "deviate replace" not in dev:
        errs.append("vendor-deviation-example.yang missing deviation/deviate replace")
    return errs


def validate_openconfig_payload(payload: Dict[str, Any], max_mtu: int = 9000) -> List[str]:
    errs: List[str] = []
    # 1. RFC 7951 root keys MUST be module-qualified (`module:container`)
    for key in payload:
        if ":" not in key:
            errs.append(f"RFC7951_MISSING_MODULE_PREFIX: Root key {key!r} must include module prefix")

    ifaces = payload.get("openconfig-interfaces:interfaces", {}).get("interface", [])
    for iface in ifaces:
        if "state" in iface:
            errs.append(f"READ_ONLY_STATE_WRITE: Cannot write directly to state/ on {iface.get('name')}!")
        cfg = iface.get("config", {})
        mtu = cfg.get("mtu", 1500)
        if not (1500 <= mtu <= max_mtu):
            errs.append(f"DEVIATION_MTU_VIOLATION: {iface.get('name')} MTU {mtu} exceeds platform cap {max_mtu}")

    nis = payload.get("openconfig-network-instance:network-instances", {}).get("network-instance", [])
    for ni in nis:
        for proto in ni.get("protocols", {}).get("protocol", []):
            bgp = proto.get("bgp", {})
            rid = bgp.get("global", {}).get("config", {}).get("router-id")
            if rid:
                ipaddress.IPv4Address(rid)
            for nbr in bgp.get("neighbors", {}).get("neighbor", []):
                ipaddress.IPv4Address(nbr["neighbor-address"])
                assert isinstance(nbr["config"]["peer-as"], int)
    return errs


def run_self_test(script_root: Path) -> int:
    print("=== 1. Auditing OpenConfig YANG 1.1 Twin config/state & Deviation Modules ===")
    y_errs = audit_yang_patterns(script_root / "yang")
    assert not y_errs, f"YANG audit failed: {y_errs}"
    print("  [PASS] openconfig-interface-demo.yang & vendor-deviation-example.yang verified.")

    print("=== 2. Validating Clean RFC 7951 OpenConfig Intent Payload ===")
    intent = json.loads((script_root / "payloads" / "openconfig-spine1-intent.json").read_text(encoding="utf-8"))
    v_ok = validate_openconfig_payload(intent, max_mtu=9000)
    assert not v_ok, f"Clean payload failed: {v_ok}"
    print("  [PASS] openconfig-spine1-intent.json passed RFC 7951, interface & BGP checks (0 errors).")

    print("=== 3. Testing Vendor Deviation Violation (MTU 9216 vs Hardware Cap 9000) ===")
    bad_mtu = json.loads(json.dumps(intent))
    bad_mtu["openconfig-interfaces:interfaces"]["interface"][0]["config"]["mtu"] = 9216
    v_mtu = validate_openconfig_payload(bad_mtu, max_mtu=9000)
    assert any("DEVIATION_MTU_VIOLATION" in e for e in v_mtu), f"Expected deviation catch, got {v_mtu}"
    print(f"  [PASS] Caught vendor deviation before push: {v_mtu[0]}")

    print("=== 4. Testing Accidental Write to Read-Only `state/` Container ===")
    bad_state = json.loads(json.dumps(intent))
    bad_state["openconfig-interfaces:interfaces"]["interface"][0]["state"] = {"oper-status": "UP"}
    v_state = validate_openconfig_payload(bad_state, max_mtu=9000)
    assert any("READ_ONLY_STATE_WRITE" in e for e in v_state), f"Expected state error, got {v_state}"
    print(f"  [PASS] Blocked write to read-only state/ leaf: {v_state[0]}")

    print("=== ALL 4 OPENCONFIG YANG, RFC 7951 & DEVIATION TESTS PASSED! ===")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenConfig YANG & JSON_IETF Validator")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    if args.self_test:
        return run_self_test(root)
    print("Run with --self-test to verify YANG patterns, RFC 7951 JSON_IETF & vendor deviations.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
