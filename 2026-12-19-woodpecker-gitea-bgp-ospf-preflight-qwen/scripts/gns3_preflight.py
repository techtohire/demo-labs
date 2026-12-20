#!/usr/bin/env python3
import json, pathlib, re, sys, urllib.request

CONF_DIR = pathlib.Path("configs")
configs = {p.stem: p.read_text(encoding="utf-8") for p in sorted(CONF_DIR.glob("*.conf"))}

c1_nets = sorted(set(re.findall(r"^\s+network\s+(\d+\.\d+\.\d+\.\d+/\d+)", configs.get("core-r1", ""), re.M)))
p3_nets = sorted(set(re.findall(r"^\s+network\s+(\d+\.\d+\.\d+\.\d+/\d+)", configs.get("peer-r3", ""), re.M)))
expected_routes = {
    "core-r1": p3_nets,
    "edge-r2": sorted(set(c1_nets + p3_nets)),
    "peer-r3": c1_nets,
}

payload = {
    "configs": configs,
    "expected_routes": expected_routes,
    "rollback_on_fail": True,
}
req = urllib.request.Request(
    "http://127.0.0.1:8190/gns3/verify",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=90) as r:
    res = json.loads(r.read().decode("utf-8"))

pathlib.Path(".preflight_gns3.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

print("============================================================")
print(" STEP 2: LIVE GNS3 FRR 8.4.4 ROUTER PRE-FLIGHT VERIFICATION")
print("============================================================")
passed = sum(1 for c in res["checks"] if c["ok"])
total = len(res["checks"])
print(f"Live GNS3 checks : {passed}/{total} passed  (rolled_back={res['rolled_back']})")
for c in res["checks"]:
    tag = "PASS" if c["ok"] else "FAIL"
    print(f"  [{tag}] {c['check']}")
print("Observed BGP RIB prefixes:")
for rtr, pfxs in sorted(res["routes_by_router"].items()):
    print(f"  {rtr}: {', '.join(pfxs) if pfxs else '(none)'}")

sys.exit(0 if res["ok"] else 1)
