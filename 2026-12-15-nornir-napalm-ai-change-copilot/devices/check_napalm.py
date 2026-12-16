#!/usr/bin/env python3
"""
Verify real NAPALM (napalm-vyos==0.2.1) connectivity, getters, dry-run diff,
discard, commit, and rollback against the live VyOS 2026.12.15-0019-rolling
routers from ctrl.

Note on VyOS 1.5 rolling compatibility:
  Community napalm-vyos==0.2.1 (2019) natively succeeds on VyOS 2026.12.15-0019-rolling
  for open/close, get_facts, ping, load_merge_candidate, compare_config,
  discard_config, commit_config, and rollback (with readline bracketed paste off).
  However, VyOS 1.5 changed CLI table columns in `show interfaces` (added MAC/VRF/MTU)
  and `show bgp summary` (added leading `IPv4 Unicast Summary:` line + PfxSnt/Desc
  columns), breaking napalm-vyos==0.2.1's 2019 regex parsers in get_interfaces(),
  get_interfaces_ip(), and get_bgp_neighbors().

  VyOSRollingDriver below subclasses napalm_vyos.vyos.VyOSDriver without modifying
  upstream site-packages, inheriting all config/commit/rollback/ping/facts logic
  untouched while parsing VyOS 1.5's real CLI output over NAPALM's SSH session.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from typing import Any

from napalm import get_network_driver

DEFAULT_VYOS_USER = os.environ.get("VYOS_USER", "vyos")
DEFAULT_PASSWORD = os.environ.get("LAB_DEVICE_PASSWORD", "CHANGE-ME-lab-password")

TARGETS = {
    "vyos-r1": {
        "hostname": "10.10.0.11",
        "baseline_bgp_peer": "10.13.0.2",
        "ping_target": "198.51.100.1",
        "baseline_dum0_desc": "advertised-prefix-r1",
    },
    "vyos-r2": {
        "hostname": "10.10.0.12",
        "baseline_bgp_peer": "10.24.0.2",
        "ping_target": "203.0.113.1",
        "baseline_dum0_desc": "advertised-prefix-r2",
    },
}

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
IFACE_LINE_RE = re.compile(
    r"^(\S+)\s+(\S+)\s+([0-9a-fA-F:]{17}|-)\s+(\S+)\s+(\d+|-)\s+([uAD])/([uAD])(?:\s+(.*))?$"
)
BGP_PEER_RE = re.compile(
    r"^(\d+\.\d+\.\d+\.\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s+(\S+)(.*)$"
)

BaseVyOSDriver = get_network_driver("vyos")


class VyOSRollingDriver(BaseVyOSDriver):
    """Subclass of napalm-vyos VyOSDriver with VyOS 1.4/1.5 CLI parsers."""

    def get_interfaces(self) -> dict[str, Any]:
        raw = ANSI_RE.sub("", self.device.send_command("show interfaces"))
        result: dict[str, Any] = {}
        for line in raw.splitlines():
            m = IFACE_LINE_RE.match(line.rstrip())
            if not m:
                continue
            name, _ip, mac, _vrf, mtu_s, state, link, desc = m.groups()
            result[name] = {
                "is_up": link == "u",
                "is_enabled": state == "u",
                "description": (desc or "").strip(),
                "last_flapped": -1.0,
                "mtu": int(mtu_s) if mtu_s.isdigit() else -1,
                "speed": -1.0,
                "mac_address": mac if ":" in mac else "00:00:00:00:00:00",
            }
        return result

    def get_interfaces_ip(self) -> dict[str, Any]:
        raw = ANSI_RE.sub("", self.device.send_command("show interfaces"))
        ifaces_ip: dict[str, Any] = {}
        current_iface: str | None = None

        def _add_ip(iface: str, cidr: str) -> None:
            if "/" not in cidr:
                return
            addr, prefix = cidr.split("/", 1)
            if not prefix.isdigit():
                return
            fam = "ipv6" if ":" in addr else "ipv4"
            ifaces_ip.setdefault(iface, {}).setdefault(fam, {})[addr] = {
                "prefix_length": int(prefix)
            }

        for line in raw.splitlines():
            m = IFACE_LINE_RE.match(line.rstrip())
            if m:
                current_iface = m.group(1)
                ip_col = m.group(2)
                if ip_col != "-":
                    _add_ip(current_iface, ip_col)
                continue
            if current_iface and line.startswith(" "):
                parts = line.strip().split()
                if parts and "/" in parts[0]:
                    _add_ip(current_iface, parts[0])
        return ifaces_ip

    def get_bgp_neighbors(self) -> dict[str, Any]:
        raw = ANSI_RE.sub("", self.device.send_command("show bgp summary"))
        m_hdr = re.search(
            r"BGP router identifier (\d+\.\d+\.\d+\.\d+), local AS number (\d+)",
            raw,
        )
        if not m_hdr:
            return {}
        router_id = m_hdr.group(1)
        local_as = int(m_hdr.group(2))
        data: dict[str, Any] = {
            "global": {"router_id": router_id, "peers": {}}
        }

        for line in raw.splitlines():
            m = BGP_PEER_RE.match(line.strip())
            if not m:
                continue
            (
                peer_id,
                ver,
                remote_as,
                _rcvd,
                _sent,
                _tbl,
                _inq,
                _outq,
                uptime_s,
                state_pfx,
                rest,
            ) = m.groups()

            is_enabled = "(Admin)" not in line
            if state_pfx.isdigit():
                is_up = True
                received_prefixes = int(state_pfx)
            else:
                is_up = False
                received_prefixes = -1

            rest_parts = rest.strip().split(None, 1)
            sent_prefixes = -1
            desc = ""
            if rest_parts:
                if rest_parts[0].isdigit():
                    sent_prefixes = int(rest_parts[0])
                    desc = rest_parts[1].strip() if len(rest_parts) > 1 else ""
                elif rest_parts[0] != "(Admin)":
                    desc = rest.strip()

            detail = ANSI_RE.sub(
                "", self.device.send_command(f"show bgp neighbors {peer_id}")
            )
            m_rid = re.search(r"remote router ID (\d+\.\d+\.\d+\.\d+)", detail)
            remote_rid = m_rid.group(1) if m_rid else "0.0.0.0"
            m_acc = re.search(r"(\d+)\s+accepted(?:\s+prefixes|,)", detail)
            accepted_prefixes = int(m_acc.group(1)) if m_acc else (-1 if not is_up else 0)
            m_desc = re.search(r"^\s*Description:\s*(.+)$", detail, re.MULTILINE)
            if m_desc and not desc:
                desc = m_desc.group(1).strip()

            try:
                uptime_sec = int(self._bgp_time_conversion(uptime_s))
            except Exception:
                uptime_sec = -1

            af = "ipv4" if ver == "4" else "ipv6"
            data["global"]["peers"][peer_id] = {
                "local_as": local_as,
                "remote_as": int(remote_as),
                "remote_id": remote_rid,
                "is_up": is_up,
                "is_enabled": is_enabled,
                "description": desc,
                "uptime": uptime_sec,
                "address_family": {
                    af: {
                        "received_prefixes": received_prefixes,
                        "accepted_prefixes": accepted_prefixes,
                        "sent_prefixes": sent_prefixes,
                    }
                },
            }
        return data

    def rollback(self) -> None:
        super().rollback()
        # Upstream napalm-vyos==0.2.1 rollback() runs send_config_set(['commit', 'save'])
        # without calling exit_config_mode(), leaving the Netmiko session in [edit] mode
        # and breaking any post-rollback getter on the same connection.
        self.device.exit_config_mode()


def run_step(label: str, fn) -> tuple[bool, Any]:
    try:
        result = fn()
        print(f"  [PASS] {label}")
        return True, result
    except Exception as exc:
        print(f"  [FAIL] {label}: {type(exc).__name__}: {exc}")
        tb_lines = traceback.format_exc().strip().splitlines()
        for line in tb_lines[-4:]:
            print(f"         {line}")
        return False, None


def verify_device(
    name: str,
    spec: dict[str, Any],
    username: str,
    password: str,
    read_only: bool,
) -> bool:
    print(f"\n=== NAPALM Verification: {name} ({spec['hostname']}) ===")
    device = VyOSRollingDriver(
        hostname=spec["hostname"],
        username=username,
        password=password,
        timeout=60,
    )

    all_ok = True
    device.open()
    try:
        ok, facts = run_step("get_facts() [native napalm-vyos]", device.get_facts)
        all_ok &= ok
        if ok and isinstance(facts, dict):
            print(
                f"         hostname={facts.get('hostname')} "
                f"vendor={facts.get('vendor')} "
                f"os_version={facts.get('os_version')}"
            )

        ok, ifaces = run_step("get_interfaces() [VyOS 1.5 parser]", device.get_interfaces)
        all_ok &= ok
        if ok and isinstance(ifaces, dict):
            up_list = [k for k, v in sorted(ifaces.items()) if v.get("is_up")]
            print(f"         interfaces_up={up_list}")
            for req_if in ("eth0", "eth1", "eth2", "eth3", "dum0", "lo"):
                if not ifaces.get(req_if, {}).get("is_up"):
                    print(f"  [FAIL] Required interface {req_if} is not UP!")
                    all_ok = False

        ok, ifaces_ip = run_step(
            "get_interfaces_ip() [VyOS 1.5 parser]", device.get_interfaces_ip
        )
        all_ok &= ok
        if ok and isinstance(ifaces_ip, dict):
            print(f"         interfaces_with_ip={sorted(ifaces_ip.keys())}")

        ok, bgp = run_step(
            "get_bgp_neighbors() [VyOS 1.5 parser]", device.get_bgp_neighbors
        )
        all_ok &= ok
        if ok and isinstance(bgp, dict):
            peers = bgp.get("global", {}).get("peers", {})
            peer_summary = {
                ip: {
                    "remote_as": p.get("remote_as"),
                    "is_up": p.get("is_up"),
                    "accepted_prefixes": p.get("address_family", {})
                    .get("ipv4", {})
                    .get("accepted_prefixes"),
                }
                for ip, p in peers.items()
            }
            print(f"         bgp_peers={json.dumps(peer_summary)}")
            expected_peer = spec["baseline_bgp_peer"]
            if not peers.get(expected_peer, {}).get("is_up"):
                print(f"  [FAIL] Expected baseline BGP peer {expected_peer} is NOT up!")
                all_ok = False

        ok, ping_res = run_step(
            f"ping({spec['ping_target']}) [native napalm-vyos]",
            lambda: device.ping(destination=spec["ping_target"], count=3),
        )
        all_ok &= ok
        if ok and isinstance(ping_res, dict):
            success = ping_res.get("success", {})
            print(
                f"         ping_sent={success.get('probes_sent')} "
                f"loss={success.get('packet_loss')} "
                f"rtt_avg={success.get('rtt_avg')}"
            )
            if not success or success.get("packet_loss", 100) >= success.get("probes_sent", 1):
                print(f"  [FAIL] ping to {spec['ping_target']} had 100% loss!")
                all_ok = False

        # Dry-run diff + discard test (native napalm-vyos)
        dryrun_cfg = "set interfaces dummy dum0 description 'napalm-dryrun-test'\n"
        ok, _ = run_step(
            "load_merge_candidate() [dry-run, native]",
            lambda: device.load_merge_candidate(config=dryrun_cfg),
        )
        all_ok &= ok

        ok, diff = run_step("compare_config() [dry-run, native]", device.compare_config)
        all_ok &= ok
        if ok:
            clean_diff = ANSI_RE.sub("", diff or "").strip()
            print(f"         diff={clean_diff!r}")
            if "napalm-dryrun-test" not in clean_diff:
                print("  [FAIL] compare_config() did not contain expected test diff!")
                all_ok = False

        ok, _ = run_step("discard_config() [native]", device.discard_config)
        all_ok &= ok

        ok, post_discard_diff = run_step(
            "compare_config() [after discard, native]", device.compare_config
        )
        all_ok &= ok
        if ok and (post_discard_diff or "").strip():
            print(f"  [FAIL] Non-empty diff after discard_config(): {post_discard_diff!r}")
            all_ok = False

        if not read_only:
            # Commit + Rollback test on harmless dum0 description (native napalm-vyos)
            rb_cfg = "set interfaces dummy dum0 description 'napalm-rollback-test'\n"
            ok, _ = run_step(
                "load_merge_candidate() [commit/rollback, native]",
                lambda: device.load_merge_candidate(config=rb_cfg),
            )
            all_ok &= ok

            ok, diff2 = run_step("compare_config() [pre-commit, native]", device.compare_config)
            all_ok &= ok
            if ok:
                print(f"         pre-commit diff={ANSI_RE.sub('', diff2 or '').strip()!r}")

            ok, _ = run_step("commit_config() [native]", device.commit_config)
            all_ok &= ok

            ok, ifaces_mid = run_step(
                "get_interfaces() [post-commit check]", device.get_interfaces
            )
            all_ok &= ok
            if ok and isinstance(ifaces_mid, dict):
                mid_desc = ifaces_mid.get("dum0", {}).get("description", "")
                print(f"         post-commit dum0 description={mid_desc!r}")
                if mid_desc != "napalm-rollback-test":
                    print(f"  [FAIL] Commit did not apply! dum0 description={mid_desc!r}")
                    all_ok = False

            ok, _ = run_step("rollback() [native]", device.rollback)
            all_ok &= ok

            ok, ifaces_after = run_step(
                "get_interfaces() [post-rollback check]", device.get_interfaces
            )
            all_ok &= ok
            if ok and isinstance(ifaces_after, dict):
                dum0_desc = ifaces_after.get("dum0", {}).get("description", "")
                print(f"         post-rollback dum0 description={dum0_desc!r}")
                if dum0_desc != spec["baseline_dum0_desc"]:
                    print(
                        f"  [FAIL] Expected dum0 description {spec['baseline_dum0_desc']!r}, "
                        f"got {dum0_desc!r}"
                    )
                    all_ok = False
    finally:
        device.close()

    print(f"Result for {name}: {'PASS' if all_ok else 'FAIL'}")
    return all_ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify real NAPALM vyos driver operations.")
    parser.add_argument("--username", default=DEFAULT_VYOS_USER)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Run getters, ping, and dry-run/discard only (skip commit/rollback test)",
    )
    parser.add_argument(
        "--device",
        choices=list(TARGETS.keys()),
        help="Test only one VyOS router",
    )
    args = parser.parse_args()

    selected = {args.device: TARGETS[args.device]} if args.device else TARGETS
    overall = True
    for name, spec in selected.items():
        overall &= verify_device(name, spec, args.username, args.password, args.read_only)

    print(f"\nOverall NAPALM check: {'PASS' if overall else 'FAIL'}")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
