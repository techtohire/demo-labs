#!/usr/bin/env python3
"""
CI/CD Operational Change Gate using Cisco pyATS / Genie Diff.
Compares pre-change and post-change Genie structured operational models (ospf + routing),
excluding volatile timer/counter noise, and exits 1 if ANY unexpected neighbor or ECMP loss occurred!
"""
import argparse
import json
import sys
from pathlib import Path
from genie.utils.diff import Diff

VOLATILE_EXCLUDES = [
    "dead_timer",
    "age",
    "checksum",
    "seq_num",
    "updated",
    "last_change",
    "in_pkts",
    "out_pkts",
    "in_octets",
    "out_octets",
    "hello_timer",
    "wait_timer",
    "lsa_cnt",
    "spf_runs_count",
    "area_scope_lsa_cksum_sum",
    "as_scope_lsa_cksum_sum",
    "spf_last_run",
    "total_lsa",
]


def load_ops_json(snap_dir: Path, pattern: str) -> dict:
    matches = sorted(snap_dir.glob(pattern))
    if not matches:
        return {}
    return json.loads(matches[0].read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pre", required=True)
    ap.add_argument("--post", required=True)
    ap.add_argument("--device", default="Dist-1")
    args = ap.parse_args()

    pre_d, post_d = Path(args.pre), Path(args.post)
    regressions = []

    for feature in ("ospf", "routing"):
        p1 = load_ops_json(pre_d, f"{feature}_*_{args.device}_ops.txt")
        p2 = load_ops_json(post_d, f"{feature}_*_{args.device}_ops.txt")
        if not p1 or not p2:
            print(f"[WARN] Missing {feature} snapshot for {args.device}")
            continue
        dd = Diff(p1, p2, exclude=VOLATILE_EXCLUDES)
        dd.findDiff()
        diff_str = str(dd).strip()
        if diff_str:
            print(f"=== OPERATIONAL DIFF DETECTED ({args.device} / {feature.upper()}) ===")
            print(diff_str)
            regressions.append((feature, diff_str))

    if regressions:
        print(f"\n[CHANGE GATE: FAIL] {len(regressions)} operational regression(s) detected on {args.device} (exit code 1)!")
        sys.exit(1)

    print(f"[CHANGE GATE: PASS] 0 unexpected OSPF/routing operational regressions on {args.device} (exit code 0)!")
    sys.exit(0)


if __name__ == "__main__":
    main()
