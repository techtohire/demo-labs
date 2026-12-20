#!/usr/bin/env python3
import json, pathlib, re, sys

CONF_DIR = pathlib.Path("configs")
routers = {p.stem: p.read_text(encoding="utf-8") for p in sorted(CONF_DIR.glob("*.conf"))}
findings = []

def add(sev, router, rule, detail):
    findings.append({"severity": sev, "router": router, "rule": rule, "detail": detail})

def iface_block(txt, iface):
    m = re.search(rf"^interface {re.escape(iface)}\n((?: .*\n)*)", txt, re.M)
    return m.group(1) if m else ""

for req in ["core-r1", "edge-r2", "peer-r3"]:
    if req not in routers:
        add("CRITICAL", req, "missing-config", f"configs/{req}.conf is missing")

if not findings:
    c1_eth0 = iface_block(routers["core-r1"], "eth0")
    e2_eth0 = iface_block(routers["edge-r2"], "eth0")
    m1 = re.search(r"ip ospf area (\S+)", c1_eth0)
    m2 = re.search(r"ip ospf area (\S+)", e2_eth0)
    a1 = m1.group(1) if m1 else "MISSING"
    a2 = m2.group(1) if m2 else "MISSING"
    if a1 != "0":
        add("CRITICAL", "core-r1", "ospf-area-mismatch", f"eth0 OSPF area is {a1}, expected area 0")
    if a2 != "0":
        add("CRITICAL", "edge-r2", "ospf-area-mismatch", f"eth0 OSPF area is {a2}, expected area 0")
    if a1 != a2:
        add("CRITICAL", "edge-r2", "ospf-area-mismatch", f"OSPF area mismatch between core-r1 eth0 (area {a1}) and edge-r2 eth0 (area {a2})")

    if "passive-interface lo" not in routers["core-r1"]:
        add("HIGH", "core-r1", "ospf-passive-lo", "Missing passive-interface lo under router ospf")
    if "passive-interface lo" not in routers["edge-r2"]:
        add("HIGH", "edge-r2", "ospf-passive-lo", "Missing passive-interface lo under router ospf")
    if "passive-interface eth1" not in routers["edge-r2"]:
        add("HIGH", "edge-r2", "ospf-passive-ebgp-link", "Missing passive-interface eth1 on eBGP border interface")

    m_e2_as = re.search(r"neighbor 10\.20\.23\.2 remote-as (\d+)", routers["edge-r2"])
    m_p3_as = re.search(r"neighbor 10\.20\.23\.1 remote-as (\d+)", routers["peer-r3"])
    e2_rem = m_e2_as.group(1) if m_e2_as else "MISSING"
    p3_rem = m_p3_as.group(1) if m_p3_as else "MISSING"
    if e2_rem != "65200":
        add("CRITICAL", "edge-r2", "bgp-asn-mismatch", f"neighbor 10.20.23.2 remote-as is {e2_rem}, expected 65200")
    if p3_rem != "65100":
        add("CRITICAL", "peer-r3", "bgp-asn-mismatch", f"neighbor 10.20.23.1 remote-as is {p3_rem}, expected 65100")

    for b_rtr in ["edge-r2", "peer-r3"]:
        if "\n bgp ebgp-requires-policy" not in routers[b_rtr]:
            add("CRITICAL", b_rtr, "bgp-ebgp-policy-required", "Missing 'bgp ebgp-requires-policy' on eBGP border router")

    for ln in routers["edge-r2"].splitlines():
        if "ip prefix-list PL-EXPORT-AS65100" in ln:
            if "0.0.0.0/0" in ln or "le 32" in ln:
                add("CRITICAL", "edge-r2", "bgp-route-leak-risk", f"Overly permissive export prefix-list entry: {ln.strip()}")
            if "10.10.12.0/30" in ln or "10.255.0." in ln:
                add("CRITICAL", "edge-r2", "bgp-underlay-leak", f"Exporting internal underlay/loopback prefix: {ln.strip()}")

    if "neighbor 10.20.23.2 route-map RM-TO-AS65200 out" not in routers["edge-r2"]:
        add("CRITICAL", "edge-r2", "bgp-missing-out-filter", "Missing outbound route-map RM-TO-AS65200 on eBGP neighbor 10.20.23.2")
    if "neighbor 10.20.23.2 route-map RM-FROM-AS65200 in" not in routers["edge-r2"]:
        add("CRITICAL", "edge-r2", "bgp-missing-in-filter", "Missing inbound route-map RM-FROM-AS65200 on eBGP neighbor 10.20.23.2")

ok = len(findings) == 0
report = {"ok": ok, "routers_checked": sorted(routers.keys()), "finding_count": len(findings), "findings": findings}
pathlib.Path(".preflight_lint.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

print("============================================================")
print(" STEP 1: BGP / OSPF STATIC SYNTAX & POLICY PRE-FLIGHT LINT")
print("============================================================")
print(f"Routers checked : {', '.join(report['routers_checked'])}")
print(f"Policy findings : {report['finding_count']}")
for f in findings:
    print(f"  [FAIL] [{f['severity']}] {f['router']} ({f['rule']}): {f['detail']}")
if ok:
    print("  [PASS] All OSPF area, passive-interface, BGP ASN, and prefix-list leak guards passed.")
sys.exit(0 if ok else 1)
