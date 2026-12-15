#!/usr/bin/env python3
"""Update simulated edge-rtr1 SNMP state atomically without restarting containers.

Examples:
  python3 sim/set-state.py show
  python3 sim/set-state.py interface eth1 down
  python3 sim/set-state.py interface eth1 up
  python3 sim/set-state.py traffic eth0 920
  python3 sim/set-state.py traffic eth0 180
  python3 sim/set-state.py bgp 198.51.100.2 down
  python3 sim/set-state.py bgp 198.51.100.2 up
  python3 sim/set-state.py reset
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

STATE_DIR = Path(__file__).resolve().parent / "state"
DEFAULT_STATE = STATE_DIR / "router-state.json"
DEFAULT_BASELINE = STATE_DIR / "router-state.baseline.json"

BGP_STATES = {
    1: "idle",
    2: "connect",
    3: "active",
    4: "opensent",
    5: "openconfirm",
    6: "established",
}


def load_state(state_path: Path, baseline_path: Path) -> dict[str, Any]:
    src = state_path if state_path.exists() else baseline_path
    if not src.exists():
        raise FileNotFoundError(f"Neither {state_path} nor {baseline_path} exists")
    with src.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp.{os.getpid()}"
    payload = json.dumps(data, indent=2) + "\n"
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def cmd_interface(state: dict[str, Any], name: str, action: str, set_admin: bool) -> str:
    for iface in state.get("interfaces", []):
        if iface.get("name") == name:
            val = 1 if action == "up" else 2
            iface["oper_status"] = val
            if set_admin:
                iface["admin_status"] = val
            return (
                f"{state.get('hostname', 'edge-rtr1')} interface {name}: "
                f"admin_status={iface['admin_status']} oper_status={iface['oper_status']}"
            )
    raise ValueError(f"Unknown interface: {name}")


def cmd_traffic(state: dict[str, Any], name: str, in_mbps: float, out_mbps: float | None) -> str:
    if in_mbps < 0 or (out_mbps is not None and out_mbps < 0):
        raise ValueError("Traffic rates must be non-negative")
    for iface in state.get("interfaces", []):
        if iface.get("name") == name:
            iface["in_mbps"] = int(in_mbps) if in_mbps.is_integer() else in_mbps
            if out_mbps is not None:
                iface["out_mbps"] = int(out_mbps) if out_mbps.is_integer() else out_mbps
            speed = iface.get("high_speed", 1000)
            pct = (float(iface["in_mbps"]) / float(speed) * 100.0) if speed else 0.0
            return (
                f"{state.get('hostname', 'edge-rtr1')} traffic {name}: "
                f"in_mbps={iface['in_mbps']} out_mbps={iface['out_mbps']} "
                f"(in_util={pct:.1f}% of {speed} Mbps)"
            )
    raise ValueError(f"Unknown interface: {name}")


def cmd_bgp(state: dict[str, Any], peer_ip: str, target: str) -> str:
    low = target.lower()
    if low == "down":
        new_state = 1
    elif low == "up":
        new_state = 6
    else:
        try:
            new_state = int(low)
        except ValueError as exc:
            raise ValueError("BGP target must be 'up', 'down', or integer 1..6") from exc
        if new_state not in BGP_STATES:
            raise ValueError("BGP numeric state must be 1..6")

    for peer in state.get("bgp_peers", []):
        if peer.get("remote_addr") == peer_ip:
            peer["state"] = new_state
            peer["established_time"] = 0
            return (
                f"{state.get('hostname', 'edge-rtr1')} bgp peer {peer_ip} "
                f"(AS {peer.get('remote_as')}): state={new_state} ({BGP_STATES[new_state]})"
            )
    raise ValueError(f"Unknown BGP peer: {peer_ip}")


def cmd_show(state: dict[str, Any]) -> str:
    lines = [f"Router: {state.get('hostname')} ({state.get('mgmt_ip')})"]
    lines.append("Interfaces:")
    for iface in state.get("interfaces", []):
        speed = iface.get("high_speed", 0)
        pct = (float(iface.get("in_mbps", 0)) / float(speed) * 100.0) if speed else 0.0
        lines.append(
            f"  {iface['name']:4s} idx={iface['index']} "
            f"admin={iface['admin_status']} oper={iface['oper_status']} "
            f"speed={speed}Mbps in={iface['in_mbps']}Mbps ({pct:.1f}%) "
            f"out={iface['out_mbps']}Mbps alias={iface['alias']}"
        )
    lines.append("BGP peers:")
    for peer in state.get("bgp_peers", []):
        st = int(peer.get("state", 1))
        lines.append(
            f"  {peer['remote_addr']:15s} AS{peer['remote_as']} "
            f"admin={peer.get('admin_status', 2)} state={st} ({BGP_STATES.get(st, '?')})"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage simulated edge-rtr1 SNMP state.")
    parser.add_argument("--state-file", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--baseline-file", type=Path, default=DEFAULT_BASELINE)

    sub = parser.add_subparsers(dest="command", required=True)

    p_if = sub.add_parser("interface", help="Set interface operational status up or down")
    p_if.add_argument("name", help="Interface name (e.g. eth1)")
    p_if.add_argument("status", choices=["up", "down"])
    p_if.add_argument("--admin", action="store_true", help="Also change admin_status")

    p_tr = sub.add_parser("traffic", help="Set interface ingress (and optional egress) Mbps")
    p_tr.add_argument("name", help="Interface name (e.g. eth0)")
    p_tr.add_argument("in_mbps", type=float)
    p_tr.add_argument("out_mbps", type=float, nargs="?", default=None)

    p_bgp = sub.add_parser("bgp", help="Set BGP peer state (up, down, or 1..6)")
    p_bgp.add_argument("peer_ip", help="Peer IPv4 address (e.g. 198.51.100.2)")
    p_bgp.add_argument("target", help="up, down, or numeric BGP FSM state 1..6")

    sub.add_parser("reset", help="Reset live state from baseline")
    sub.add_parser("show", help="Display current simulated router state")

    args = parser.parse_args()

    try:
        if args.command == "reset":
            if not args.baseline_file.exists():
                raise FileNotFoundError(f"Baseline file missing: {args.baseline_file}")
            with args.baseline_file.open("r", encoding="utf-8") as fh:
                baseline = json.load(fh)
            atomic_write_json(args.state_file, baseline)
            print(f"{baseline.get('hostname', 'edge-rtr1')} state reset to baseline")
            return 0

        state = load_state(args.state_file, args.baseline_file)

        if args.command == "show":
            print(cmd_show(state))
            return 0

        if args.command == "interface":
            msg = cmd_interface(state, args.name, args.status, args.admin)
        elif args.command == "traffic":
            msg = cmd_traffic(state, args.name, args.in_mbps, args.out_mbps)
        elif args.command == "bgp":
            msg = cmd_bgp(state, args.peer_ip, args.target)
        else:
            raise ValueError(f"Unsupported command: {args.command}")

        atomic_write_json(args.state_file, state)
        print(msg)
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
