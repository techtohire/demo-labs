#!/usr/bin/env python3
"""Diagnostic tool: run Batfish testRoutePolicies() on border-1 RM-TO-ISP for a given prefix."""
import sys
from pybatfish.client.session import Session
from pybatfish.datamodel.route import BgpRoute

prefix = sys.argv[1] if len(sys.argv) > 1 else "10.50.10.0/24"
bf = Session(host="127.0.0.1")
bf.set_network("ag-batfish-bgp-gate")
df = bf.q.testRoutePolicies(
    nodes="border-1",
    policies="RM-TO-ISP",
    direction="out",
    inputRoutes=[BgpRoute(network=prefix, originatorIp="10.50.0.10", originType="igp", protocol="bgp")],
).answer(snapshot="pr_cand").frame()
for _, r in df.iterrows():
    print(f"Node: {r['Node']} | Policy: {r['Policy_Name']} | Prefix: {prefix} | Action: {r['Action']}")
    for tr in r.get("Trace", []):
        print(f"  Trace: {tr}")
