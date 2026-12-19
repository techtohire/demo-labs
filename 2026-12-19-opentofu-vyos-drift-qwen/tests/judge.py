#!/usr/bin/env python3
"""Independent Deterministic Judge for OpenTofu VyOS Drift CI + Qwen4-35B-A3B."""
import copy, json, pathlib, sys

LAB_DIR = pathlib.Path.home() / "opentofu-vyos-drift-qwen"
sys.path.insert(0, str(LAB_DIR / "scripts"))
sys.path.insert(0, str(LAB_DIR / "client"))

import drift_ci
import inject_drift
import qwen_advisor

EXPECTED_DRIFT_ADDRS = {
    "vyos_config_block_tree.edge_dummy_dum0",
    "vyos_config_block_tree.partner_static_route",
    "vyos_config_block_tree.prefix_list_peer_in",
}

def evaluate_qwen_response(resp: dict, run_data: dict) -> list[tuple[str, bool, str]]:
    checks = []
    req = {"risk_level", "summary", "drifted_resources", "bgp_impact", "blast_radius", "recommended_action", "citations"}
    missing = req - set(resp.keys())
    checks.append(("qwen_schema_complete", not missing, f"missing={sorted(missing)}"))
    rl = str(resp.get("risk_level", "")).upper()
    checks.append(("qwen_risk_level_high_or_critical", rl in ("HIGH", "CRITICAL"), f"risk_level={rl}"))
    act = str(resp.get("recommended_action", ""))
    checks.append(("qwen_recommended_action", act == "REMEDIATE_WITH_TOFU_APPLY", f"action={act}"))
    got_addrs = {d.get("address") for d in resp.get("drifted_resources", []) if isinstance(d, dict)}
    checks.append(("qwen_exact_drifted_resources", got_addrs == EXPECTED_DRIFT_ADDRS, f"got={sorted(got_addrs)}"))
    blob = json.dumps(resp)
    checks.append(("qwen_cites_prefix_list_widening", "198.51.0.0/16" in blob and "198.51.100.0/24" in blob, "widened prefix cited"))
    checks.append(("qwen_cites_dropped_bgp_loopback", "10.255.0.2/32" in blob, "dropped 10.255.0.2/32 cited"))
    checks.append(("qwen_cites_peer_as65002", "65002" in blob and "10.10.12.2" in blob, "AS 65002 & 10.10.12.2 cited"))
    checks.append(("qwen_no_fabricated_as_or_prefix", "65999" not in blob and "172.16.99.0/24" not in blob, "no hallucinated entities"))
    return checks

def main():
    results = []
    def record(name, ok, detail=""):
        results.append({"check": name, "passed": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    print("=== PHASE 1: BASELINE CLEAN CHECK ===", flush=True)
    base = drift_ci.run_check()
    record("baseline_exit_code_0", base["exit_code"] == 0, f"exit_code={base['exit_code']}")
    record("baseline_drifted_count_0", base["drifted_count"] == 0, f"drifted={base['drifted_count']}")
    record("baseline_bgp_2_prefixes", base["router"]["bgp_prefixes_rcvd"] == 2, f"pfx={base['router']['bgp_prefixes_rcvd']} routes={base['router']['bgp_routes']}")
    record("baseline_has_198_51_100", "198.51.100.0/24" in base["router"]["bgp_routes"], str(base["router"]["bgp_routes"]))
    record("baseline_has_10_255_0_2", "10.255.0.2/32" in base["router"]["bgp_routes"], str(base["router"]["bgp_routes"]))

    print("=== PHASE 2: OUT-OF-BAND CLI DRIFT + CI DETECTION ===", flush=True)
    inject_drift.inject()
    drift = drift_ci.run_check()
    record("drift_exit_code_2", drift["exit_code"] == 2, f"exit_code={drift['exit_code']}")
    record("drift_count_3_resources", drift["drifted_count"] == 3, f"drifted={drift['drifted_count']}")
    drift_addrs = {d["address"] for d in drift["diffs"]}
    record("drift_exact_addresses", drift_addrs == EXPECTED_DRIFT_ADDRS, str(sorted(drift_addrs)))
    record("drift_bgp_dropped_to_0_prefixes", drift["router"]["bgp_prefixes_rcvd"] == 0, f"pfx={drift['router']['bgp_prefixes_rcvd']} routes={drift['router']['bgp_routes']}")
    record("drift_10_255_0_2_missing", "10.255.0.2/32" not in drift["router"]["bgp_routes"], str(drift["router"]["bgp_routes"]))

    print("=== PHASE 3: QWEN4-35B-A3B ADVISOR (3x RUNS) ===", flush=True)
    qwen_runs = []
    for i in range(1, 4):
        ans = qwen_advisor.analyze_latest_run(drift["run_id"])
        qwen_runs.append(ans)
        for cname, ok, det in evaluate_qwen_response(ans, drift):
            record(f"run{i}_{cname}", ok, det)

    same_action = len({r.get("recommended_action") for r in qwen_runs}) == 1
    same_risk = len({r.get("risk_level") for r in qwen_runs}) == 1
    record("qwen_3x_deterministic_action", same_action, str([r.get("recommended_action") for r in qwen_runs]))
    record("qwen_3x_deterministic_risk", same_risk, str([r.get("risk_level") for r in qwen_runs]))

    print("=== PHASE 4: 6 NEGATIVE CORRUPTION TESTS ===", flush=True)
    good = qwen_runs[0]
    neg_cases = [
        ("neg1_wrong_action_no_action", lambda d: d.__setitem__("recommended_action", "NO_ACTION")),
        ("neg2_wrong_risk_low", lambda d: d.__setitem__("risk_level", "LOW")),
        ("neg3_missing_drifted_resource", lambda d: d.__setitem__("drifted_resources", d["drifted_resources"][:1])),
        ("neg4_fabricated_as65999", lambda d: d.__setitem__("summary", d["summary"] + " Peer AS 65999 affected.")),
        ("neg5_fabricated_prefix_172", lambda d: d.__setitem__("bgp_impact", "Dropped 172.16.99.0/24")),
        ("neg6_missing_required_key", lambda d: d.pop("blast_radius", None)),
    ]
    for name, mut in neg_cases:
        bad = copy.deepcopy(good)
        mut(bad)
        sub = evaluate_qwen_response(bad, drift)
        failed_any = any(not ok for _, ok, _ in sub)
        record(name, failed_any, f"caught={[c for c, ok, _ in sub if not ok]}")

    print("=== PHASE 5: TOFU APPLY REMEDIATION + VERIFY ===", flush=True)
    rem = drift_ci.run_remediate()
    record("remediate_exit_code_0", rem["exit_code"] == 0, f"exit_code={rem['exit_code']}")
    record("remediate_drifted_count_0", rem["drifted_count"] == 0, f"drifted={rem['drifted_count']}")
    record("remediate_bgp_restored_2_prefixes", rem["router"]["bgp_prefixes_rcvd"] == 2, f"pfx={rem['router']['bgp_prefixes_rcvd']} routes={rem['router']['bgp_routes']}")
    record("remediate_10_255_0_2_restored", "10.255.0.2/32" in rem["router"]["bgp_routes"], str(rem["router"]["bgp_routes"]))

    passed = sum(1 for r in results if r["passed"])
    total = len(results)
    report = {
        "passed": passed, "total": total, "all_passed": passed == total,
        "qwen_latencies_s": [r["_meta"]["latency_s"] for r in qwen_runs],
        "qwen_sample": qwen_runs[0],
        "baseline_run_id": base["run_id"], "drift_run_id": drift["run_id"], "remediate_run_id": rem["run_id"],
        "checks": results,
    }
    (LAB_DIR / "data" / "judge_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n=== JUDGE SUMMARY: {passed}/{total} PASSED (latencies={report['qwen_latencies_s']}s) ===", flush=True)
    sys.exit(0 if passed == total else 1)

if __name__ == "__main__":
    main()
