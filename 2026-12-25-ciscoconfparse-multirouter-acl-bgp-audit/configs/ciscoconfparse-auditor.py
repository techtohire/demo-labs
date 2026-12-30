#!/usr/bin/env python3
import json, re, subprocess, sys
from loguru import logger
logger.remove()
from ciscoconfparse import CiscoConfParse

ROUTERS = [
    {"name": "R1-Edge",   "ip": "10.130.99.11", "expected_asn": "65431"},
    {"name": "R2-Core",   "ip": "10.130.99.12", "expected_asn": "65432"},
    {"name": "R3-Branch", "ip": "10.130.99.13", "expected_asn": "65433"},
]
APPROVED_ASNS = {"65431", "65432", "65433"}

def fetch_cfg(ip):
    cmd = ["ssh", "-i", "/root/.ssh/id_ed25519", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=5", f"root@{ip}", "vtysh -c 'show running-config'"]
    return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)

def audit_router(r):
    raw = fetch_cfg(r["ip"])
    parse = CiscoConfParse(raw.splitlines(), syntax="ios", ignore_blank_lines=False)
    violations = []

    bgp_objs = parse.find_objects(r"^router bgp\s+\d+")
    if not bgp_objs:
        violations.append("missing_router_bgp")
        asn_found = None
        peers = []
    else:
        bgp = bgp_objs[0]
        asn_found = bgp.text.split()[-1]
        if asn_found != r["expected_asn"]:
            violations.append(f"unexpected_local_asn:{asn_found}")

        peers = []
        for child in bgp.re_search_children(r"neighbor\s+\S+\s+remote-as\s+\d+"):
            m = re.search(r"neighbor\s+(\S+)\s+remote-as\s+(\d+)", child.text)
            if m:
                peer_ip, ras = m.group(1), m.group(2)
                peers.append({"peer": peer_ip, "remote_as": ras})
                if ras not in APPROVED_ASNS:
                    violations.append(f"unapproved_bgp_peer:{peer_ip}:AS{ras}")

        af_children = [c.text.strip() for c in bgp.all_children]
        for p in peers:
            pip = p["peer"]
            if p["remote_as"] in APPROVED_ASNS:
                if not any(f"neighbor {pip} prefix-list PERMIT-CORP-NETS in" in ln for ln in af_children):
                    violations.append(f"missing_in_prefix_list:{pip}")
                if not any(f"neighbor {pip} prefix-list PERMIT-CORP-NETS out" in ln for ln in af_children):
                    violations.append(f"missing_out_prefix_list:{pip}")

    if not parse.find_objects(r"^ip prefix-list PERMIT-CORP-NETS"):
        violations.append("missing_global_prefix_list_PERMIT-CORP-NETS")

    return {
        "router": r["name"], "mgmt_ip": r["ip"], "local_asn": asn_found,
        "peers": peers, "compliant": len(violations) == 0, "violations": violations,
    }

def main():
    report = [audit_router(r) for r in ROUTERS]
    all_ok = all(x["compliant"] for x in report)
    print(json.dumps({"compliant": all_ok, "routers": report}, indent=2))
    sys.exit(0 if all_ok else 2)

if __name__ == "__main__":
    main()
