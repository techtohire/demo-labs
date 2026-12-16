#!/usr/bin/env python3
"""
Rollback all three routers (`vyos-r1`, `frr-core`, `vyos-r2`) to a known-good
configuration snapshot (defaults to `devices/baseline`) over SSH and verify
that OSPF and eBGP remain up cleanly.

Usage:
  python3 devices/rollback.py                      # restore seeded baseline
  python3 devices/rollback.py --target compliant   # restore compliant snapshot
  python3 devices/rollback.py --config-dir <path>  # restore arbitrary snapshot
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from deploy import deploy_from_dir


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Roll back vyos-r1, frr-core, and vyos-r2 to a baseline or target config directory."
    )
    parser.add_argument(
        "--target",
        choices=("baseline", "compliant"),
        default="baseline",
        help="Named snapshot under devices/ to restore (default: baseline).",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="Explicit directory to restore (overrides --target).",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Skip waiting for OSPF/BGP convergence after rollback.",
    )
    args = parser.parse_args()

    target_dir = args.config_dir if args.config_dir is not None else (SCRIPT_DIR / args.target)
    if not target_dir.is_dir():
        print(f"ERROR: Rollback target directory does not exist: {target_dir}", file=sys.stderr)
        return 1

    print(f"=== Initiating router rollback using snapshot: {target_dir} ===")
    rc = deploy_from_dir(target_dir, wait_routing=not args.no_wait)
    if rc == 0:
        print("=== Rollback succeeded; OSPF and eBGP verified UP ===")
    return rc


if __name__ == "__main__":
    sys.exit(rc := main())
