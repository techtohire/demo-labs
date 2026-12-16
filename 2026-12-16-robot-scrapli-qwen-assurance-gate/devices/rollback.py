#!/usr/bin/env python3
"""
Roll back all three routers (`vyos-r1`, `frr-core`, `vyos-r2`) to a known-good
configuration snapshot (defaults to `devices/baseline`) over SSH and verify
that OSPF and eBGP converge cleanly.

Usage:
  python3 devices/rollback.py                                # restore baseline
  python3 devices/rollback.py --target good                  # restore good change
  python3 devices/rollback.py --config-dir /srv/deploy/last_good_snapshot
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from deploy import deploy_from_dir


TARGET_DIRS = {
    "baseline": SCRIPT_DIR / "baseline",
    "good": SCRIPT_DIR / "changes" / "good",
    "broken": SCRIPT_DIR / "changes" / "broken",
    "fixed": SCRIPT_DIR / "changes" / "fixed",
}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Roll back vyos-r1, frr-core, and vyos-r2 to a baseline or snapshot directory."
    )
    parser.add_argument(
        "--target",
        choices=tuple(TARGET_DIRS.keys()),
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
    parser.add_argument(
        "--settle-seconds",
        type=int,
        default=15,
        help="Seconds to settle if --no-wait is specified (default: 15).",
    )
    parser.add_argument(
        "--max-wait",
        type=int,
        default=90,
        help="Maximum seconds to wait for OSPF/BGP convergence (default: 90).",
    )
    args = parser.parse_args()

    target_dir = args.config_dir if args.config_dir is not None else TARGET_DIRS[args.target]
    if not target_dir.is_dir():
        print(f"ERROR: Rollback target directory does not exist: {target_dir}", file=sys.stderr)
        return 1

    print(f"=== Initiating router rollback using snapshot: {target_dir} ===")
    rc = deploy_from_dir(
        target_dir,
        wait_routing=not args.no_wait,
        settle_seconds=max(0, args.settle_seconds),
        max_wait=max(10, args.max_wait),
    )
    if rc == 0 and not args.no_wait:
        print("=== Rollback succeeded; OSPF and eBGP verified UP ===")
    return rc


if __name__ == "__main__":
    sys.exit(main())
