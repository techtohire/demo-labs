#!/usr/bin/env python3
"""NAPALM Transactional eBGP Provisioning, Compliance Validation & Atomic Rollback Engine.

Runs inside NAPALM-Ctrl (10.98.0.10/24) against Arista cEOS SPINE-1, LEAF-1, and LEAF-2 via eAPI.
"""
import json
import os
import pathlib
import sys
import time

from napalm import get_network_driver

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAND_DIR = BASE_DIR / "configs" / "candidates"
OUT_DIR = BASE_DIR / "outputs"
COMPLIANCE_SPEC = BASE_DIR / "configs" / "compliance-spine1.yaml"

EAPI_USER = os.environ.get("LAB_EAPI_USER", "netadmin")
EAPI_PASS = os.environ.get("LAB_EAPI_PASS", "NapalmLab2026!")

FABRIC = {
    "SPINE-1": "10.98.0.11",
    "LEAF-1":  "10.98.0.21",
    "LEAF-2":  "10.98.0.22",
}


def open_eos(host: str):
    driver = get_network_driver("eos")
    dev = driver(
        hostname=host,
        username=EAPI_USER,
        password=EAPI_PASS,
        optional_args={"transport": "http", "port": 80},
    )
    dev.open()
    return dev


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []

    def rec(name: str, ok: bool, detail: str):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok, detail))

    print("=== STEP 1: NAPALM load_merge_candidate -> compare_config -> commit_config ===")
    diffs = {}
    for name, ip in FABRIC.items():
        with open_eos(ip) as dev:
            dev.load_merge_candidate(filename=str(CAND_DIR / f"{name}.cfg"))
            diff = dev.compare_config()
            diffs[name] = diff
            if diff.strip():
                print(f"\n--- Pre-Commit Diff for {name} ({ip}) ---")
                print(diff[:600])
                dev.commit_config()
                print(f"[OK] Committed eBGP fabric config on {name}")
            else:
                dev.discard_config()
                print(f"[=] {name} already matches candidate config")
    rec("NAPALM Transactional Merge & Commit (3/3 Switches)", True, "SPINE-1, LEAF-1, LEAF-2 committed via eAPI")

    print("\n[+] Waiting 12s for Spine-Leaf eBGP convergence (AS 65000 <-> 65001/65002)...")
    time.sleep(12)

    print("\n=== STEP 2: VENDOR-AGNOSTIC NAPALM GETTERS (get_facts + get_bgp_neighbors) ===")
    telemetry = {}
    for name, ip in FABRIC.items():
        with open_eos(ip) as dev:
            facts = dev.get_facts()
            bgp = dev.get_bgp_neighbors()
            cfg = dev.get_config(retrieve="running")["running"]
            (OUT_DIR / f"{name}-running.cfg").write_text(cfg)
            telemetry[name] = {"facts": facts, "bgp_neighbors": bgp}
            peers = bgp.get("global", {}).get("peers", {})
            up_peers = [p for p, info in peers.items() if info.get("is_up")]
            print(f"    {name:8s} | model={facts.get('model')} | os={facts.get('os_version')} | eBGP_up={up_peers}")

    (OUT_DIR / "napalm-telemetry.json").write_text(json.dumps(telemetry, indent=2))
    spine_peers = telemetry["SPINE-1"]["bgp_neighbors"]["global"]["peers"]
    bgp_ok = (
        spine_peers.get("10.60.1.2", {}).get("is_up") is True
        and spine_peers.get("10.60.2.2", {}).get("is_up") is True
    )
    rec("NAPALM get_bgp_neighbors() Spine-Leaf eBGP Convergence", bgp_ok,
        f"SPINE-1 peers up: {[k for k, v in spine_peers.items() if v.get('is_up')]}")

    print("\n=== STEP 3: NAPALM DECLARATIVE COMPLIANCE REPORT (SPINE-1) ===")
    with open_eos(FABRIC["SPINE-1"]) as dev:
        comp = dev.compliance_report(str(COMPLIANCE_SPEC))
    (OUT_DIR / "napalm-compliance-report.json").write_text(json.dumps(comp, indent=2))
    comp_ok = comp.get("complies") is True
    rec("NAPALM compliance_report() Against YAML Policy", comp_ok,
        f"complies={comp.get('complies')}, skipped={comp.get('skipped')}")

    print("\n=== STEP 4: ATOMIC TRANSACTIONAL ROLLBACK TEST (SPINE-1) ===")
    bad_cfg = "interface Loopback999\n   description UNAUTHORIZED-TEST-CHANGE\n   ip address 192.0.2.254/32\n"
    with open_eos(FABRIC["SPINE-1"]) as dev:
        dev.load_merge_candidate(config=bad_cfg)
        pre_diff = dev.compare_config()
        print("--- Staging unwanted Loopback999 candidate diff ---")
        print(pre_diff.strip())
        dev.commit_config()
        after_commit = dev.get_interfaces_ip()
        has_lo999 = "Loopback999" in after_commit
        print(f"    After commit: Loopback999 present={has_lo999}")
        dev.rollback()
        after_rb = dev.get_interfaces_ip()
        gone_lo999 = "Loopback999" not in after_rb
        print(f"    After device.rollback(): Loopback999 removed={gone_lo999}")
    rec("NAPALM Atomic Commit -> Rollback Verification", has_lo999 and gone_lo999,
        f"present_after_commit={has_lo999}, removed_after_rollback={gone_lo999}")

    print("\n=== STEP 5: END-TO-END TENANT DATA-PLANE PING (LEAF-1 -> LEAF-2 VIA SPINE-1) ===")
    with open_eos(FABRIC["LEAF-1"]) as dev:
        ping_res = dev.ping("10.62.20.1", source="10.61.10.1", count=4)
    succ = ping_res.get("success", {})
    ping_ok = succ.get("packet_loss") == 0 and len(succ.get("results", [])) >= 3
    rec("NAPALM device.ping() Tenant-A (10.61.10.1) -> Tenant-B (10.62.20.1)", ping_ok,
        f"probes_sent={succ.get('probes_sent')}, packet_loss={succ.get('packet_loss')}, rtt_avg={succ.get('rtt_avg')}ms")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== SUMMARY: {passed}/{len(results)} CHECKS PASSED ===")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
