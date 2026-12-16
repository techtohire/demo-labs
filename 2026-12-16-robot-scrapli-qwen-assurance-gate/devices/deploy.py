#!/usr/bin/env python3
"""
Deploy router configurations from a git checkout or snapshot directory
to the real GNS3 routers (`vyos-r1`, `frr-core`, `vyos-r2`) over SSH.

Called by the CI pipeline (`ci/pipeline.py`):
  python3 /home/netops/rf-lab/devices/deploy.py --config-dir <run_dir>/candidate --no-wait --settle-seconds 15

Supports both `<config-dir>/devices/{vyos-r1.set,vyos-r2.set,frr-core/}` and
flat `<config-dir>/{vyos-r1.set,vyos-r2.set,frr-core/}`.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ssh_util import (
    push_frr_dir,
    push_vyos_set_file,
    resolve_devices_root,
    vyos_jump_for,
    wait_for_routing,
)


def deploy_from_dir(
    config_dir: Path,
    wait_routing: bool = False,
    settle_seconds: int = 15,
    max_wait: int = 75,
) -> int:
    dev_root = resolve_devices_root(config_dir)
    print(f"=== Deploying router configs from {dev_root} ===")

    vyos_r1_file = dev_root / "vyos-r1.set"
    frr_core_dir = dev_root / "frr-core"
    vyos_r2_file = dev_root / "vyos-r2.set"

    deployed = 0
    if vyos_r1_file.is_file():
        push_vyos_set_file("vyos-r1", "10.20.0.1", vyos_r1_file)
        deployed += 1
        time.sleep(1)

    if (frr_core_dir / "frr.conf").is_file():
        push_frr_dir(frr_core_dir, host="10.12.0.2", user="netops")
        deployed += 1
        time.sleep(1)

    if vyos_r2_file.is_file():
        jump = vyos_jump_for("10.23.0.2")
        push_vyos_set_file("vyos-r2", "10.23.0.2", vyos_r2_file, jump_host=jump)
        deployed += 1

    if deployed == 0:
        print(f"ERROR: No router configs found under {dev_root}", file=sys.stderr)
        return 1

    if wait_routing:
        ok = wait_for_routing(max_wait=max_wait)
        if not ok:
            print("ERROR: Routing did not re-converge after deploy.", file=sys.stderr)
            return 1
    elif settle_seconds > 0:
        print(f"=== Waiting {settle_seconds}s for routing state to settle (Robot will judge) ===")
        time.sleep(settle_seconds)

    print(f"=== Deploy complete ({deployed} routers updated) ===")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deploy router configs from a directory over SSH to vyos-r1, frr-core, and vyos-r2."
    )
    parser.add_argument(
        "--config-dir",
        required=True,
        type=Path,
        help="Path containing `devices/` or router config files directly.",
    )
    parser.add_argument(
        "--settle-seconds",
        type=int,
        default=15,
        help="Seconds to wait for OSPF/BGP to converge or flap when not waiting for convergence (default: 15).",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Do not require routing convergence; settle for --settle-seconds and exit 0 so Robot is the judge.",
    )
    parser.add_argument(
        "--wait-routing",
        action="store_true",
        help="Wait for OSPF FULL and eBGP Established convergence after applying configs.",
    )
    parser.add_argument(
        "--max-wait",
        type=int,
        default=75,
        help="Maximum seconds to wait when --wait-routing is set (default: 75).",
    )
    args = parser.parse_args()

    wait_routing = args.wait_routing and not args.no_wait
    return deploy_from_dir(
        args.config_dir,
        wait_routing=wait_routing,
        settle_seconds=max(0, args.settle_seconds),
        max_wait=max(10, args.max_wait),
    )


if __name__ == "__main__":
    sys.exit(main())
