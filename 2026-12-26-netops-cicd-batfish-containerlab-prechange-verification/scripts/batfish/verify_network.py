#!/usr/bin/env python3
"""NetOps CI/CD Pre-Change Verification Gate (Batfish Live + Offline Deterministic Verifier).

Validates multi-router BGP session compatibility, prefix-list default-route leak guards,
management SSH ACL least-privilege rules, and Containerlab digital-twin topology integrity.

Usage:
  python3 verify_network.py --self-test
  python3 verify_network.py --snapshot-dir ../configs/baseline --clab ../clab/topology.clab.yml
  python3 verify_network.py --batfish-host 127.0.0.1 --snapshot-dir ../configs/baseline
"""
from __future__ import annotations

import argparse
import ipaddress
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class RouterModel:
    hostname: str
    local_asn: Optional[int] = None
    interfaces: Dict[str, ipaddress.IPv4Interface] = field(default_factory=dict)
    bgp_neighbors: Dict[str, int] = field(default_factory=dict)  # peer_ip -> remote_as
    prefix_lists: List[Tuple[str, str, str]] = field(default_factory=list)  # (name, action, prefix)
    acl_lines: Dict[str, List[str]] = field(default_factory=dict)


def parse_router_config(path: Path) -> RouterModel:
    text = path.read_text(encoding="utf-8")
    hostname = path.stem
    model = RouterModel(hostname=hostname)
    cur_iface: Optional[str] = None
    cur_acl: Optional[str] = None
    in_bgp = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("!"):
            continue

        m_host = re.match(r"^hostname\s+(\S+)", line)
        if m_host:
            model.hostname = m_host.group(1)
            continue

        m_if = re.match(r"^interface\s+(\S+)", line)
        if m_if:
            cur_iface = m_if.group(1)
            cur_acl = None
            in_bgp = False
            continue

        m_acl = re.match(r"^ip access-list extended\s+(\S+)", line)
        if m_acl:
            cur_acl = m_acl.group(1)
            cur_iface = None
            in_bgp = False
            model.acl_lines.setdefault(cur_acl, [])
            continue

        m_bgp = re.match(r"^router bgp\s+(\d+)", line)
        if m_bgp:
            model.local_asn = int(m_bgp.group(1))
            cur_iface = None
            cur_acl = None
            in_bgp = True
            continue

        m_pl = re.match(r"^ip prefix-list\s+(\S+)\s+seq\s+\d+\s+(permit|deny)\s+(\S+)", line)
        if m_pl:
            model.prefix_lists.append((m_pl.group(1), m_pl.group(2), m_pl.group(3)))
            continue

        if cur_iface:
            m_ip = re.match(r"^ip address\s+(\d+\.\d+\.\d+\.\d+/\d+)", line)
            if m_ip:
                model.interfaces[cur_iface] = ipaddress.IPv4Interface(m_ip.group(1))
            continue

        if cur_acl and re.match(r"^\d+\s+(permit|deny)\s+", line):
            model.acl_lines[cur_acl].append(line)
            continue

        if in_bgp:
            m_nbr = re.match(r"^neighbor\s+(\d+\.\d+\.\d+\.\d+)\s+remote-as\s+(\d+)", line)
            if m_nbr:
                model.bgp_neighbors[m_nbr.group(1)] = int(m_nbr.group(2))

    return model


def verify_snapshot_offline(snapshot_dir: Path, clab_path: Optional[Path] = None) -> List[str]:
    """Deterministic offline verification modeling core Batfish pre-change assertions."""
    violations: List[str] = []
    cfg_files = sorted(snapshot_dir.glob("*.cfg"))
    if not cfg_files:
        return [f"NO_CONFIGS: No .cfg files found in {snapshot_dir}"]

    routers: Dict[str, RouterModel] = {}
    ip_owner: Dict[str, Tuple[str, str, ipaddress.IPv4Interface]] = {}

    for cfg in cfg_files:
        r = parse_router_config(cfg)
        routers[r.hostname] = r
        for ifname, iface in r.interfaces.items():
            ip_str = str(iface.ip)
            if ip_str in ip_owner:
                prev_r, prev_if, _ = ip_owner[ip_str]
                violations.append(
                    f"DUPLICATE_IP: {ip_str} configured on both {prev_r}:{prev_if} and {r.hostname}:{ifname}"
                )
            ip_owner[ip_str] = (r.hostname, ifname, iface)

    # 1. BGP Session Compatibility (equivalent to bf.q.bgpSessionCompatibility())
    for rname, router in routers.items():
        if router.local_asn is None:
            violations.append(f"BGP_MISSING_ASN: {rname} has no router bgp block")
            continue
        for peer_ip, expected_remote_as in router.bgp_neighbors.items():
            if peer_ip not in ip_owner:
                violations.append(
                    f"BGP_UNREACHABLE_PEER: {rname} peers with {peer_ip} (AS {expected_remote_as}) not found in snapshot"
                )
                continue
            peer_host, _, peer_iface = ip_owner[peer_ip]
            peer_router = routers[peer_host]
            if peer_router.local_asn != expected_remote_as:
                violations.append(
                    f"BGP_ASN_MISMATCH: {rname} expects {peer_host} ({peer_ip}) in AS {expected_remote_as}, "
                    f"but {peer_host} runs local AS {peer_router.local_asn}"
                )
            # Confirm symmetric peering back to an IP on router in the same subnet
            matching_local_ips = [
                str(local_if.ip)
                for local_if in router.interfaces.values()
                if local_if.network == peer_iface.network
            ]
            if not matching_local_ips:
                violations.append(
                    f"BGP_SUBNET_MISMATCH: {rname} has no interface in {peer_iface.network} to reach {peer_host}:{peer_ip}"
                )
            elif not any(
                lip in peer_router.bgp_neighbors and peer_router.bgp_neighbors[lip] == router.local_asn
                for lip in matching_local_ips
            ):
                violations.append(
                    f"BGP_ASYMMETRIC_PEER: {peer_host} does not peer back to {rname} ({matching_local_ips}) as AS {router.local_asn}"
                )

    # 2. Outbound Prefix-List Safety (prevent accidental 0.0.0.0/0 default route leak)
    for rname, router in routers.items():
        for pl_name, action, prefix in router.prefix_lists:
            if action == "permit" and prefix == "0.0.0.0/0":
                violations.append(
                    f"DEFAULT_ROUTE_LEAK: {rname} prefix-list {pl_name} permits 0.0.0.0/0 outbound!"
                )

    # 3. Management SSH ACL Policy (enforce 10.99.0.0/24 jump-host only)
    for rname, router in routers.items():
        mgmt_rules = router.acl_lines.get("ACL-MGMT-IN", [])
        if not mgmt_rules:
            violations.append(f"ACL_MISSING: {rname} missing mandatory ACL-MGMT-IN")
            continue
        for rule in mgmt_rules:
            if re.search(r"\bpermit\s+tcp\s+any\s+any\s+eq\s+22\b", rule):
                violations.append(
                    f"ACL_OVERPERMISSIVE_SSH: {rname} ACL-MGMT-IN allows SSH from ANY ({rule})"
                )

    # 4. Containerlab Topology Check (if provided)
    if clab_path is not None:
        if not clab_path.exists():
            violations.append(f"CLAB_MISSING: Topology file not found at {clab_path}")
        else:
            clab_text = clab_path.read_text(encoding="utf-8")
            for rname in routers:
                if f"{rname}:" not in clab_text:
                    violations.append(f"CLAB_NODE_MISSING: Router {rname} absent from {clab_path.name}")

    return violations


def run_live_batfish(batfish_host: str, snapshot_dir: Path) -> List[str]:
    """Run live Pybatfish assertions against a running Batfish container."""
    try:
        from pybatfish.client.session import Session
        from pybatfish.datamodel.flow import HeaderConstraints
    except ImportError as exc:
        raise RuntimeError(
            "pybatfish is not installed. Run `pip install pybatfish` or use --offline-demo."
        ) from exc

    violations: List[str] = []
    bf = Session(host=batfish_host)
    bf.set_network("netops-prechange-lab")
    bf.init_snapshot(str(snapshot_dir), name="pr-candidate", overwrite=True)

    # 1. BGP Session Compatibility
    bgp_df = bf.q.bgpSessionCompatibility().answer().frame()
    bad_bgp = bgp_df[bgp_df["Configured_Status"] != "UNIQUE_MATCH"]
    for _, row in bad_bgp.iterrows():
        violations.append(
            f"BATFISH_BGP_INCOMPATIBLE: {row['Node']} -> {row['Remote_Node']} ({row['Configured_Status']})"
        )

    # 2. Unauthorized SSH Reachability Check (from non-management subnet 10.10.1.50 -> loopback0)
    ssh_df = (
        bf.q.reachability(
            headers=HeaderConstraints(srcIps="10.10.1.50", dstIps="10.255.0.1", ipProtocols=["TCP"], dstPorts="22"),
            actions="ACCEPTED",
        )
        .answer()
        .frame()
    )
    if not ssh_df.empty:
        violations.append(f"BATFISH_SSH_VIOLATION: Unauthorized SSH accepted ({len(ssh_df)} traces)")

    return violations


def run_self_test(script_root: Path) -> int:
    baseline_dir = script_root / "configs" / "baseline"
    broken_leaf = script_root / "configs" / "candidate-broken" / "leaf1.cfg"
    clab_yml = script_root / "clab" / "topology.clab.yml"

    print("[TEST 1] Verifying clean baseline snapshot + Containerlab topology...")
    v_base = verify_snapshot_offline(baseline_dir, clab_yml)
    assert not v_base, f"Expected 0 violations on baseline, got: {v_base}"
    print("  PASS: Baseline passed all BGP, prefix-list, ACL & Containerlab checks (0 violations).")

    print("[TEST 2] Merging broken PR leaf1.cfg against baseline spines & leaf2...")
    import shutil
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for cfg in baseline_dir.glob("*.cfg"):
            shutil.copy2(cfg, tmp_dir / cfg.name)
        shutil.copy2(broken_leaf, tmp_dir / "leaf1.cfg")
        v_broken = verify_snapshot_offline(tmp_dir, clab_yml)

    print(f"  Caught {len(v_broken)} pre-change violations on broken PR:")
    for item in v_broken:
        print(f"    - {item}")

    codes = {v.split(":")[0] for v in v_broken}
    required = {"BGP_ASN_MISMATCH", "DEFAULT_ROUTE_LEAK", "ACL_OVERPERMISSIVE_SSH"}
    missing = required - codes
    assert not missing, f"Self-test missed expected violation classes: {missing}"
    print("  PASS: All 3 intentional defects caught BEFORE merge (BGP ASN, 0.0.0.0/0 leak, SSH ACL)!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="NetOps CI/CD Batfish & Offline Pre-Change Verifier")
    parser.add_argument("--snapshot-dir", type=Path, help="Directory of router .cfg files")
    parser.add_argument("--clab", type=Path, default=None, help="Optional Containerlab YAML topology")
    parser.add_argument("--batfish-host", type=str, default=None, help="Live Batfish host (optional)")
    parser.add_argument("--self-test", action="store_true", help="Run built-in baseline vs broken PR test")
    args = parser.parse_args()

    script_root = Path(__file__).resolve().parents[1]
    if args.self_test:
        return run_self_test(script_root)

    if not args.snapshot_dir:
        parser.error("Provide --snapshot-dir or --self-test")

    if args.batfish_host:
        violations = run_live_batfish(args.batfish_host, args.snapshot_dir)
    else:
        violations = verify_snapshot_offline(args.snapshot_dir, args.clab)

    if violations:
        print(f"PRE-CHANGE GATE FAILED ({len(violations)} violations):")
        for v in violations:
            print(f"  [FAIL] {v}")
        return 1

    print("PRE-CHANGE GATE PASSED (0 violations).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
