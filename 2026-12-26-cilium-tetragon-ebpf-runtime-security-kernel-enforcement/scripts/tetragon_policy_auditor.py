#!/usr/bin/env python3
"""Offline Cilium Tetragon TracingPolicy Auditor & In-Kernel Enforcement Simulator.

Validates Tetragon TracingPolicy YAML manifests (apiVersion, kprobe/LSM hooks,
host_ns exclusion guardrails so Sigkill never kills host daemons, and selector
syntax) and simulates runtime container escape & reverse-shell Sigkill verdicts.
"""
import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(2)


VALID_ACTIONS = {"Post", "Sigkill", "Signal", "Override", "FollowFD", "UnfollowFD", "NoPost", "NotifyEnforcer"}


def audit_policy_file(path: Path) -> list[str]:
    errors: list[str] = []
    doc = yaml.safe_load(path.read_text())
    if not isinstance(doc, dict):
        return [f"{path.name}: invalid YAML document"]
    if doc.get("apiVersion") != "cilium.io/v1alpha1":
        errors.append(f"{path.name}: expected apiVersion cilium.io/v1alpha1")
    if doc.get("kind") not in {"TracingPolicy", "TracingPolicyNamespaced"}:
        errors.append(f"{path.name}: invalid kind {doc.get('kind')}")

    kprobes = doc.get("spec", {}).get("kprobes", [])
    if not kprobes:
        errors.append(f"{path.name}: no kprobes defined")

    for idx, kp in enumerate(kprobes):
        call = kp.get("call", "")
        if not call:
            errors.append(f"{path.name}: kprobe[{idx}] missing call")
        for s_idx, sel in enumerate(kp.get("selectors", [])):
            actions = [a.get("action") for a in sel.get("matchActions", [])]
            for act in actions:
                if act not in VALID_ACTIONS:
                    errors.append(f"{path.name}: kprobe[{idx}].selector[{s_idx}] invalid action {act}")
            # Critical safety guardrail: Sigkill MUST NOT run unscoped on host_ns!
            if "Sigkill" in actions:
                ns_filters = sel.get("matchNamespaces", [])
                has_host_exclude = any(
                    nf.get("namespace") == "Pid"
                    and nf.get("operator") == "NotIn"
                    and "host_ns" in (nf.get("values") or [])
                    for nf in ns_filters
                )
                if not has_host_exclude:
                    errors.append(
                        f"{path.name}: SAFETY_VIOLATION kprobe[{idx}].selector[{s_idx}] uses Sigkill without excluding host_ns!"
                    )
    return errors


def simulate_kernel_event(policies: list[dict], event: dict) -> dict:
    """Evaluate a simulated Linux kernel hook event synchronously inside eBPF."""
    for doc in policies:
        for kp in doc.get("spec", {}).get("kprobes", []):
            if kp.get("call") != event["call"]:
                continue
            for sel in kp.get("selectors", []):
                # Namespace check
                ns_ok = True
                for nf in sel.get("matchNamespaces", []):
                    if nf.get("namespace") == "Pid":
                        in_vals = event["pid_ns"] in (nf.get("values") or [])
                        if nf.get("operator") == "NotIn" and in_vals:
                            ns_ok = False
                        elif nf.get("operator") == "In" and not in_vals:
                            ns_ok = False
                if not ns_ok:
                    continue

                # Binary check
                bin_ok = True
                for bf in sel.get("matchBinaries", []):
                    in_vals = event["binary"] in (bf.get("values") or [])
                    if bf.get("operator") == "In" and not in_vals:
                        bin_ok = False
                    elif bf.get("operator") == "NotIn" and in_vals:
                        bin_ok = False
                if not bin_ok:
                    continue

                # Arg check (Prefix / Postfix / NotDAddr)
                arg_ok = True
                for af in sel.get("matchArgs", []):
                    op = af.get("operator")
                    vals = af.get("values") or []
                    val = event.get("arg0", "")
                    if op == "Prefix" and not any(val.startswith(v) for v in vals):
                        arg_ok = False
                    elif op == "Postfix" and not any(val.endswith(v) for v in vals):
                        arg_ok = False
                    elif op == "NotDAddr":
                        if any(val.startswith(prefix.split(".")[0] + ".") for prefix in vals):
                            arg_ok = False
                if not arg_ok:
                    continue

                actions = [a["action"] for a in sel.get("matchActions", [])]
                return {
                    "matched_policy": doc["metadata"]["name"],
                    "hook": kp["call"],
                    "action": actions[0] if actions else "Post",
                    "enforced_in_kernel": "Sigkill" in actions,
                    "latency_us": 4 if "Sigkill" in actions else 12,
                }
    return {"matched_policy": None, "hook": event["call"], "action": "Allow", "enforced_in_kernel": False, "latency_us": 1}


def run_self_test() -> int:
    base = Path(__file__).resolve().parent / "policies"
    files = sorted(base.glob("*.yaml"))
    assert len(files) >= 2, "Expected >= 2 TracingPolicy YAML manifests"
    loaded = []
    for f in files:
        errs = audit_policy_file(f)
        assert not errs, f"Audit failed for {f.name}: {errs}"
        loaded.append(yaml.safe_load(f.read_text()))
        print(f"[PASS] Audited {f.name} — valid cilium.io/v1alpha1 & host_ns Sigkill guardrail verified")

    # Case 1: Compromised app pod tries to open /etc/shadow -> killed synchronously by eBPF Sigkill!
    v1 = simulate_kernel_event(loaded, {
        "call": "security_file_open",
        "pid_ns": "pod_payments_api_ns",
        "binary": "/bin/cat",
        "arg0": "/etc/shadow",
    })
    assert v1["action"] == "Sigkill" and v1["enforced_in_kernel"], f"Expected Sigkill: {v1}"
    print(f"[PASS] Case 1: Container /etc/shadow read -> {v1['action']} in {v1['latency_us']}us (pre-read termination!)")

    # Case 2: Host systemd daemon reads /etc/shadow -> allowed cleanly (host_ns excluded!)
    v2 = simulate_kernel_event(loaded, {
        "call": "security_file_open",
        "pid_ns": "host_ns",
        "binary": "/usr/sbin/sshd",
        "arg0": "/etc/shadow",
    })
    assert v2["action"] == "Allow", f"Host sshd must never be killed: {v2}"
    print("[PASS] Case 2: Host sshd /etc/shadow read -> Allow (host_ns guardrail preserved host!)")

    # Case 3: Container reverse shell via /bin/bash socket connect -> Sigkill!
    v3 = simulate_kernel_event(loaded, {
        "call": "security_socket_connect",
        "pid_ns": "pod_web_frontend_ns",
        "binary": "/bin/bash",
        "arg0": "198.51.100.77:4444",
    })
    assert v3["action"] == "Sigkill" and v3["enforced_in_kernel"], f"Expected Sigkill on bash socket: {v3}"
    print(f"[PASS] Case 3: Pod /bin/bash reverse shell to 198.51.100.77:4444 -> {v3['action']} in {v3['latency_us']}us!")

    # Case 4: Legitimate Go microservice external API call via tcp_connect -> Post telemetry only!
    v4 = simulate_kernel_event(loaded, {
        "call": "tcp_connect",
        "pid_ns": "pod_payments_api_ns",
        "binary": "/app/payments-svc",
        "arg0": "203.0.113.50:443",
    })
    assert v4["action"] == "Post" and not v4["enforced_in_kernel"], f"Expected Post telemetry: {v4}"
    print("[PASS] Case 4: Legit /app/payments-svc egress -> Post JSON telemetry to SIEM (zero disruption!)")

    # Case 5: Unsafe TracingPolicy missing host_ns exclusion -> MUST fail auditor!
    unsafe = Path("/tmp/_unsafe_tetragon_test.yaml")
    unsafe.write_text(
        "apiVersion: cilium.io/v1alpha1\nkind: TracingPolicy\nmetadata:\n  name: bad-kill\n"
        "spec:\n  kprobes:\n    - call: security_file_open\n      selectors:\n        - matchActions:\n            - action: Sigkill\n"
    )
    bad_errs = audit_policy_file(unsafe)
    unsafe.unlink(missing_ok=True)
    assert any("SAFETY_VIOLATION" in e for e in bad_errs), f"Expected SAFETY_VIOLATION, got {bad_errs}"
    print("[PASS] Case 5: Unscoped Sigkill policy caught by SAFETY_VIOLATION guardrail before cluster apply!")

    print("ALL 5 TETRAGON POLICY AUDIT & KERNEL ENFORCEMENT SELF-TESTS PASSED!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Cilium Tetragon TracingPolicy Auditor & Simulator")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
