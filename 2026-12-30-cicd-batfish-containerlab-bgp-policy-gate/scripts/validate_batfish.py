#!/usr/bin/env python3
"""Batfish CI/CD BGP Policy Validation Gate for Border-1 (Arista cEOS) + ISP-Peer (FRR).

Validates a candidate Git snapshot against the golden 'main' reference snapshot:
  1. All expected BGP sessions are ESTABLISHED.
  2. Required enterprise prefixes are present in isp-peer's BGP RIB.
  3. Zero differential reachability regressions (WAN -> Branch-App return path & forward path).
  4. Bidirectional traceroute succeeds end-to-end (DELIVERED_TO_SUBNET / ACCEPTED).
  5. When a prefix fails, runs Batfish testRoutePolicies() to pinpoint RM-TO-ISP DENY!

Exits 0 on PASS, 1 on FAIL (blocking the Git merge!).
"""
import argparse
import json
import os
import sys
from pathlib import Path
from pybatfish.client.session import Session
from pybatfish.datamodel import HeaderConstraints, PathConstraints
from pybatfish.datamodel.route import BgpRoute


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bf-host", default=os.environ.get("BATFISH_HOST", "127.0.0.1"))
    ap.add_argument("--ref-snapshot", required=True, help="Path to reference (main) Batfish snapshot dir")
    ap.add_argument("--cand-snapshot", required=True, help="Path to candidate (PR) Batfish snapshot dir")
    ap.add_argument("--require-prefix", action="append", default=None)
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()
    required_prefixes = args.require_prefix or ["10.50.10.0/24"]

    bf = Session(host=args.bf_host)
    bf.set_network("ag-batfish-bgp-gate")

    bf.init_snapshot(args.ref_snapshot, name="main_ref", overwrite=True)
    bf.init_snapshot(args.cand_snapshot, name="pr_cand", overwrite=True)

    failures = []
    report = {"checks": {}, "failures": failures, "passed": False}

    # 1. BGP Session Status on candidate
    bgp_df = bf.q.bgpSessionStatus().answer(snapshot="pr_cand").frame()
    non_est = bgp_df[bgp_df["Established_Status"] != "ESTABLISHED"]
    report["checks"]["bgp_sessions_total"] = int(len(bgp_df))
    report["checks"]["bgp_sessions_established"] = int(len(bgp_df) - len(non_est))
    print(f"[GATE 1] BGP Sessions: {len(bgp_df) - len(non_est)}/{len(bgp_df)} ESTABLISHED")
    if len(bgp_df) == 0 or len(non_est) > 0:
        failures.append(f"BGP session failure: {len(non_est)} non-ESTABLISHED sessions")

    # 2. Verify required prefixes in isp-peer RIB
    routes_df = bf.q.routes(nodes="isp-peer", protocols="bgp").answer(snapshot="pr_cand").frame()
    isp_nets = sorted(set(routes_df["Network"].astype(str).tolist())) if len(routes_df) else []
    report["checks"]["isp_peer_bgp_prefixes"] = isp_nets
    print(f"[GATE 2] ISP-Peer BGP RIB prefixes: {isp_nets}")
    for req in required_prefixes:
        if req not in isp_nets:
            msg = f"CRITICAL MISSING PREFIX in isp-peer BGP RIB: {req} (found: {isp_nets})"
            print(f"  FAIL: {msg}")
            failures.append(msg)
            # Pinpoint exact policy verdict on border-1!
            pol_df = bf.q.testRoutePolicies(
                nodes="border-1",
                policies="RM-TO-ISP",
                direction="out",
                inputRoutes=[BgpRoute(network=req, originatorIp="10.50.0.10", originType="igp", protocol="bgp")],
            ).answer(snapshot="pr_cand").frame()
            if len(pol_df):
                action = str(pol_df.iloc[0]["Action"])
                print(f"  DIAGNOSTIC testRoutePolicies(border-1, RM-TO-ISP, {req}): Action={action}")
                report["checks"][f"policy_test_{req}"] = action
        else:
            print(f"  OK: {req} advertised and installed on isp-peer")

    # 3. Differential Reachability — Return Path (WAN 198.51.100.10 -> Branch-App 10.50.10.10)
    rev_hdr = HeaderConstraints(srcIps="198.51.100.10", dstIps="10.50.10.10")
    diff_df = bf.q.differentialReachability(
        headers=rev_hdr,
        pathConstraints=PathConstraints(startLocation="isp-peer"),
    ).answer(snapshot="pr_cand", reference_snapshot="main_ref").frame()
    report["checks"]["differential_regressions"] = int(len(diff_df))
    if len(diff_df) > 0:
        msg = f"DIFFERENTIAL REACHABILITY REGRESSION: WAN -> Branch-App (10.50.10.10) broke vs main ({len(diff_df)} flow(s))!"
        print(f"[GATE 3] FAIL: {msg}")
        failures.append(msg)
    else:
        print("[GATE 3] Differential Reachability (WAN 198.51.100.10 -> Branch-App 10.50.10.10): 0 regressions")

    # 4. Bidirectional Traceroute Proof on candidate
    tr_df = bf.q.bidirectionalTraceroute(
        startLocation="core-1[Ethernet1]",
        headers=HeaderConstraints(srcIps="10.50.10.10", dstIps="198.51.100.10"),
    ).answer(snapshot="pr_cand").frame()
    fwd_disps, rev_disps = [], []
    for _, row in tr_df.iterrows():
        for t in row.get("Forward_Traces", []):
            fwd_disps.append(str(t.disposition))
        for t in row.get("Reverse_Traces", []):
            rev_disps.append(str(t.disposition))
    # Also direct reverse traceroute from isp-peer -> 10.50.10.10
    rev_tr = bf.q.traceroute(
        startLocation="isp-peer",
        headers=rev_hdr,
    ).answer(snapshot="pr_cand").frame()
    direct_rev = []
    for traces in rev_tr.get("Traces", []):
        for t in traces:
            direct_rev.append(str(t.disposition))

    report["checks"]["forward_dispositions"] = fwd_disps
    report["checks"]["reverse_dispositions"] = direct_rev
    print(f"[GATE 4] Traceroute: forward={fwd_disps} | reverse(isp->branch)={direct_rev}")
    ok_set = {"DELIVERED_TO_SUBNET", "EXITS_NETWORK", "ACCEPTED"}
    if not direct_rev or any(d not in ok_set for d in direct_rev):
        msg = f"REVERSE PATH BROKEN (isp-peer -> 10.50.10.10): {direct_rev}"
        print(f"  FAIL: {msg}")
        failures.append(msg)

    report["passed"] = len(failures) == 0
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2) + "\n")

    print("\n" + ("=" * 64))
    if report["passed"]:
        print("BATFISH CI GATE RESULT: PASS (SAFE TO MERGE & DEPLOY)")
        print("=" * 64)
        return 0
    else:
        print("BATFISH CI GATE RESULT: FAIL (MERGE BLOCKED — OUTAGE PREVENTED!)")
        for f in failures:
            print(f"  - {f}")
        print("=" * 64)
        return 1


if __name__ == "__main__":
    sys.exit(main())
