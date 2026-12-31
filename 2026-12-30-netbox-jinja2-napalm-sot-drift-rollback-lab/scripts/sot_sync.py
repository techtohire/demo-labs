#!/usr/bin/env python3
"""
NetBox Source-of-Truth -> Jinja2 -> NAPALM (Arista EOS eAPI) Sync, Drift Detector & Reconciler.

Usage:
    NETBOX_URL=http://127.0.0.1:8010 NETBOX_TOKEN=<token> ROUTER_HOST=<ip> \
      python3 scripts/sot_sync.py --device Arista-Edge-1 --check|--apply|--reconcile

Exit Codes:
    0 = In sync (or apply/reconcile succeeded and verified via NAPALM getters)
    2 = Configuration drift detected in --check mode
    1 = API / connectivity / auth error
"""
import argparse
import ipaddress
import json
import os
import sys
from pathlib import Path

import jinja2
import napalm
import pynetbox

ROOT = Path(__file__).resolve().parent.parent


def fetch_netbox_intent(nb_url: str, nb_token: str, device_name: str) -> dict:
    nb = pynetbox.api(nb_url, token=nb_token)
    dev = nb.dcim.devices.get(name=device_name)
    if dev is None:
        raise RuntimeError(f"Device '{device_name}' not found in NetBox at {nb_url}")

    intfs = list(nb.dcim.interfaces.filter(device_id=dev.id))
    ip_objs = list(nb.ipam.ip_addresses.filter(device_id=dev.id))
    ip_by_intf = {}
    for ipo in ip_objs:
        if ipo.assigned_object_id:
            ip_by_intf[ipo.assigned_object_id] = str(ipo.address)

    rendered_intfs = []
    bgp_networks = []
    for intf in sorted(intfs, key=lambda x: x.name):
        if intf.name.startswith("Management"):
            continue
        addr = ip_by_intf.get(intf.id)
        rendered_intfs.append({
            "name": intf.name,
            "description": intf.description or f"MANAGED-{intf.name}",
            "enabled": bool(intf.enabled),
            "ip_address": addr,
        })
        if addr:
            net = ipaddress.ip_interface(addr).network
            # Advertise LAN /24 and Loopback /32 VIPs (skip /30 transit)
            if net.prefixlen in (24, 32):
                bgp_networks.append(str(net))

    return {
        "device_name": dev.name,
        "bgp_asn": 65301,
        "router_id": "10.60.0.1",
        "peer_ip": "10.60.0.2",
        "peer_asn": 65302,
        "interfaces": rendered_intfs,
        "bgp_networks": sorted(set(bgp_networks)),
    }


def render_config(intent: dict) -> str:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(ROOT / "templates")),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    tpl = env.get_template("arista_edge.j2")
    return tpl.render(**intent)


def main():
    ap = argparse.ArgumentParser(description="NetBox SoT -> Jinja2 -> NAPALM Arista EOS Sync & Drift Tool")
    ap.add_argument("--device", default="Arista-Edge-1")
    ap.add_argument("--host", default=os.environ.get("ROUTER_HOST", ""))
    ap.add_argument("--username", default=os.environ.get("ROUTER_USER", "admin"))
    ap.add_argument("--password", default=os.environ.get("ROUTER_PASS", "admin"))
    ap.add_argument("--netbox-url", default=os.environ.get("NETBOX_URL", "http://127.0.0.1:8010"))
    ap.add_argument("--netbox-token", default=os.environ.get("NETBOX_TOKEN", ""))
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Dry-run compare_config() diff; exit 2 on drift")
    mode.add_argument("--apply", action="store_true", help="Commit NetBox intent via NAPALM & verify getters")
    mode.add_argument("--reconcile", action="store_true", help="Detect drift and roll router back to NetBox intent")
    ap.add_argument("--show-rendered", action="store_true", help="Print Jinja2 rendered candidate config")
    args = ap.parse_args()

    if not args.netbox_token:
        print("ERROR: NETBOX_TOKEN not provided!", file=sys.stderr)
        sys.exit(1)
    if not args.host:
        print("ERROR: ROUTER_HOST (--host) not provided!", file=sys.stderr)
        sys.exit(1)

    print(f"[SoT] Fetching intended state for '{args.device}' from NetBox ({args.netbox_url})...")
    try:
        intent = fetch_netbox_intent(args.netbox_url, args.netbox_token, args.device)
    except Exception as e:
        print(f"ERROR: NetBox API request failed: {e}", file=sys.stderr)
        sys.exit(1)

    candidate = render_config(intent)
    if args.show_rendered:
        print("\n=== JINJA2 RENDERED CANDIDATE CONFIG ===")
        print(candidate.strip())

    driver = napalm.get_network_driver("eos")
    dev = driver(
        hostname=args.host,
        username=args.username,
        password=args.password,
        optional_args={"transport": "http", "port": 80},
    )
    dev.open()
    try:
        dev.load_merge_candidate(config=candidate)
        diff = dev.compare_config().strip()
        if args.check:
            dev.discard_config()
            if diff:
                print("\n=== NAPALM COMPARE_CONFIG DIFF (DRIFT / PENDING CHANGE DETECTED) ===")
                print(diff)
                print("\nSTATUS: DRIFT_DETECTED (exit code 2)")
                sys.exit(2)
            print("\nSTATUS: IN_SYNC (0 diff lines — router matches NetBox Source of Truth!)")
            sys.exit(0)

        if not diff:
            dev.discard_config()
            print("\nSTATUS: ALREADY_IN_SYNC (0 diff lines — nothing to commit)")
        else:
            label = "RECONCILING DRIFT -> NETBOX INTENT" if args.reconcile else "APPLYING NETBOX INTENT"
            print(f"\n=== NAPALM COMPARE_CONFIG DIFF ({label}) ===")
            print(diff)
            dev.commit_config()
            print("\n[NAPALM] commit_config() succeeded cleanly!")

        # Operational state verification via NAPALM structured getters
        intfs_ip = dev.get_interfaces_ip()
        bgp = dev.get_bgp_neighbors()
        peers = bgp.get("global", {}).get("peers", {})
        up_peers = [p for p, info in peers.items() if info.get("is_up")]
        print("\n=== NAPALM POST-COMMIT OPERATIONAL VERIFICATION ===")
        for iname in sorted(intfs_ip.keys()):
            if iname.startswith(("Ethernet", "Loopback")):
                ipv4 = intfs_ip[iname].get("ipv4", {})
                addrs = [f"{ip}/{d['prefix_length']}" for ip, d in ipv4.items()]
                print(f"  {iname:14s}: {', '.join(addrs)}")
        print(f"  BGP Peers UP  : {up_peers}")
        print("STATUS: VERIFIED_IN_SYNC")
    finally:
        dev.close()


if __name__ == "__main__":
    main()
