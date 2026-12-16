#!/usr/bin/env python3
"""Iterative AI-assisted OPA/Conftest policy generator with OPA as the judge.

Reads docs/baseline.md and sample normalized router JSONs, asks the local LLM
(qwen4-35b-a3b) to generate policy/router_baseline.rego and unit tests
policy/router_baseline_test.rego, then runs:
  1. opa fmt --diff
  2. opa check
  3. opa test -v

Real OPA errors are fed back to the model for up to --max-rounds rounds.
Every round is logged honestly to policy/policygen_log.json (with URL/key
redacted). Policies are only written to policy/ after explicit human approval
(or --auto-approve for non-interactive verification).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Allow running either as `python3 policy/policygen.py` or `python3 -m policy.policygen`
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from policy.llm_client import LLMClient, LLMClientError  # noqa: E402


POLICY_FILENAME = "router_baseline.rego"
TEST_FILENAME = "router_baseline_test.rego"
MIN_EXPECTED_TESTS = 6


def discover_samples(explicit_samples: Optional[List[str]]) -> List[Path]:
    if explicit_samples:
        found = [Path(s) for s in explicit_samples]
        missing = [str(p) for p in found if not p.is_file()]
        if missing:
            raise FileNotFoundError(f"Sample JSON file(s) not found: {', '.join(missing)}")
        return found

    live_dir = REPO_ROOT / "configs" / "live"
    if live_dir.is_dir():
        live_files = sorted(live_dir.glob("*.json"))
        if live_files:
            # Prefer a representative edge + core set if available
            preferred_names = ["vyos-r1.json", "frr-core.json", "vyos-r2.json"]
            ordered = [live_dir / n for n in preferred_names if (live_dir / n).is_file()]
            for p in live_files:
                if p not in ordered:
                    ordered.append(p)
            return ordered

    configs_dir = REPO_ROOT / "configs"
    if configs_dir.is_dir():
        samples = sorted(configs_dir.glob("sample_*.json"))
        if samples:
            return samples
        any_json = sorted(configs_dir.glob("*.json"))
        if any_json:
            return any_json

    raise FileNotFoundError(
        "No sample JSON files found in configs/live/*.json or configs/sample_*.json. "
        "Pass --samples explicitly."
    )


def run_cmd(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def get_opa_version(opa_bin: str) -> str:
    try:
        rc, out, err = run_cmd([opa_bin, "version"], REPO_ROOT)
        if rc == 0:
            for line in out.splitlines():
                if line.lower().startswith("version:"):
                    return line.split(":", 1)[1].strip()
            return out.strip().splitlines()[0] if out.strip() else "unknown"
        return f"error (rc={rc}): {err.strip()}"
    except FileNotFoundError:
        return "not-installed"


def parse_opa_test_counts(stdout: str) -> Tuple[int, int, int]:
    pass_count = len(re.findall(r":\s+PASS\b", stdout))
    fail_count = len(re.findall(r":\s+FAIL\b", stdout))
    err_count = len(re.findall(r":\s+ERROR\b", stdout))
    total = pass_count + fail_count + err_count
    return total, pass_count, fail_count + err_count


def run_opa_checks(opa_bin: str, work_dir: Path) -> Dict[str, Any]:
    files = [POLICY_FILENAME, TEST_FILENAME]

    # 1. opa fmt --diff
    fmt_rc, fmt_out, fmt_err = run_cmd([opa_bin, "fmt", "--diff", *files], work_dir)
    fmt_passed = (fmt_rc == 0) and (fmt_out.strip() == "") and (fmt_err.strip() == "")

    # 2. opa check
    chk_rc, chk_out, chk_err = run_cmd([opa_bin, "check", *files], work_dir)
    chk_passed = chk_rc == 0

    # 3. opa test -v
    tst_rc, tst_out, tst_err = run_cmd([opa_bin, "test", "-v", *files], work_dir)
    total_tests, pass_tests, fail_tests = parse_opa_test_counts(tst_out)
    tst_passed = (tst_rc == 0) and (fail_tests == 0) and (pass_tests >= MIN_EXPECTED_TESTS)

    errors_summary: List[str] = []
    if not fmt_passed:
        if fmt_rc != 0:
            errors_summary.append(f"opa fmt exited {fmt_rc} (parse or formatting error)")
        else:
            errors_summary.append("opa fmt --diff reported formatting differences")
    if not chk_passed:
        combined = f"{chk_out}\n{chk_err}"
        if "if keyword is required" in combined or "contains keyword is required" in combined:
            errors_summary.append("opa check caught Rego v0 syntax (missing Rego v1 'if'/'contains' keywords)")
        elif "rego_parse_error" in combined:
            errors_summary.append("opa check caught rego_parse_error")
        elif "rego_type_error" in combined:
            errors_summary.append("opa check caught rego_type_error")
        elif "rego_compile_error" in combined or "rego_unsafe_var_error" in combined:
            errors_summary.append("opa check caught Rego compile/unsafe-variable error")
        else:
            errors_summary.append(f"opa check failed (exit {chk_rc})")
    if not tst_passed:
        if tst_rc != 0 or fail_tests > 0:
            errors_summary.append(
                f"opa test failed ({pass_tests} passed, {fail_tests} failed/errored, exit {tst_rc})"
            )
        elif pass_tests < MIN_EXPECTED_TESTS:
            errors_summary.append(
                f"opa test ran only {pass_tests} passing tests (minimum {MIN_EXPECTED_TESTS} expected)"
            )

    all_passed = fmt_passed and chk_passed and tst_passed
    return {
        "opa_fmt": {
            "passed": fmt_passed,
            "returncode": fmt_rc,
            "stdout": fmt_out,
            "stderr": fmt_err,
        },
        "opa_check": {
            "passed": chk_passed,
            "returncode": chk_rc,
            "stdout": chk_out,
            "stderr": chk_err,
        },
        "opa_test": {
            "passed": tst_passed,
            "returncode": tst_rc,
            "test_count": total_tests,
            "pass_count": pass_tests,
            "fail_count": fail_tests,
            "stdout": tst_out,
            "stderr": tst_err,
        },
        "all_passed": all_passed,
        "errors_summary": errors_summary,
    }


def extract_rego_files(response_text: str) -> Tuple[Optional[str], Optional[str]]:
    """Extract router_baseline.rego and router_baseline_test.rego from LLM output."""
    text = response_text.replace("\r\n", "\n")

    # Strategy 1: Explicit file markers followed by fenced code blocks
    marker_pattern = re.compile(
        r"(?:^|\n)\s*(?:#{1,4}\s*FILE:\s*|\*\*|`)?(?:policy/)?(router_baseline(?:_test)?\.rego)(?:\*\*|`)?\s*\n+"
        r"```(?:rego|opa)?\s*\n(.*?)```",
        re.DOTALL | re.IGNORECASE,
    )
    extracted: Dict[str, str] = {}
    for match in marker_pattern.finditer(text):
        fname = match.group(1).lower()
        code = match.group(2).strip("\n") + "\n"
        extracted[fname] = code

    if POLICY_FILENAME in extracted and TEST_FILENAME in extracted:
        return extracted[POLICY_FILENAME], extracted[TEST_FILENAME]

    # Strategy 2: All fenced code blocks, classify by presence of test_ rules
    blocks = re.findall(r"```(?:rego|opa)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    blocks = [b.strip("\n") + "\n" for b in blocks if b.strip()]
    if len(blocks) >= 2:
        policy_code = None
        test_code = None
        for b in blocks:
            if re.search(r"(?m)^\s*test_[a-zA-Z0-9_]+", b):
                if test_code is None:
                    test_code = b
            elif re.search(r"(?m)^\s*deny\b", b):
                if policy_code is None:
                    policy_code = b
        if policy_code and test_code:
            return policy_code, test_code
        return blocks[0], blocks[1]

    return extracted.get(POLICY_FILENAME), extracted.get(TEST_FILENAME)


def build_system_prompt() -> str:
    return (
        "You are a senior network security and Policy-as-Code engineer. "
        "You write clean, accurate Open Policy Agent (OPA) Rego policies for Conftest "
        "and thorough OPA Rego unit tests. "
        "Always output complete, self-contained Rego files using the exact requested file headers "
        "and fenced ```rego code blocks, with no extra commentary inside the code blocks."
    )


def build_round1_user_prompt(baseline_text: str, samples: List[Tuple[str, str]]) -> str:
    samples_block = []
    for name, body in samples:
        samples_block.append(f"### Sample JSON: {name}\n```json\n{body.strip()}\n```")
    joined_samples = "\n\n".join(samples_block)

    return (
        "Generate an OPA/Conftest policy file and a matching OPA unit test file that enforce "
        "the network security baseline below against our normalized router configuration JSON.\n\n"
        "Requirements:\n"
        "1. Output TWO files:\n"
        "   - `router_baseline.rego` in `package main` with `deny` rules for Conftest.\n"
        "   - `router_baseline_test.rego` in `package main` with OPA unit tests (`test_*`) "
        "covering BOTH compliant and non-compliant inputs for EVERY baseline rule.\n"
        "2. Each deny message must be a clear plain-English string mentioning `input.device` "
        "and the specific failure (including the BGP neighbor IP for BGP neighbor failures).\n"
        "3. Pay close attention to the exact JSON field names and types in the sample files "
        "(including `wan_interface` being `null` on core routers and `bgp.enabled` being `false` "
        "on routers without BGP).\n"
        "4. Keep `router_baseline_test.rego` concise by defining reusable base compliant fixtures "
        "(one edge router and one core router) and overriding only the field(s) under test in each test case.\n"
        "5. Return both files using these exact headers (with no extra prose outside the code blocks):\n"
        "### FILE: router_baseline.rego\n"
        "```rego\n<policy code>\n```\n"
        "### FILE: router_baseline_test.rego\n"
        "```rego\n<unit test code>\n```\n\n"
        "## Network Security Baseline (docs/baseline.md)\n\n"
        f"{baseline_text.strip()}\n\n"
        "## Sample Normalized Router JSON\n\n"
        f"{joined_samples}\n"
    )


def build_feedback_user_prompt(
    round_num: int,
    prev_policy: str,
    prev_test: str,
    checks: Dict[str, Any],
    prior_summaries: List[str],
) -> str:
    sections: List[str] = [
        f"Round {round_num - 1} failed OPA verification. Fix ALL issues reported by OPA below "
        "and return BOTH complete updated files (`router_baseline.rego` and `router_baseline_test.rego`)."
    ]

    if prior_summaries:
        sections.append("Summary of earlier rounds:\n" + "\n".join(f"- {s}" for s in prior_summaries))

    fmt = checks["opa_fmt"]
    if not fmt["passed"]:
        sections.append(
            f"### opa fmt --diff (exit {fmt['returncode']})\n"
            f"STDOUT:\n```\n{fmt['stdout'].strip() or '(empty)'}\n```\n"
            f"STDERR:\n```\n{fmt['stderr'].strip() or '(empty)'}\n```\n"
            "Note: OPA canonical formatting requires tabs for indentation and exact spacing shown in the diff."
        )

    chk = checks["opa_check"]
    if not chk["passed"]:
        chk_block = (
            f"### opa check (exit {chk['returncode']})\n"
            f"STDOUT:\n```\n{chk['stdout'].strip() or '(empty)'}\n```\n"
            f"STDERR:\n```\n{chk['stderr'].strip() or '(empty)'}\n```"
        )
        combined_err = chk["stdout"] + "\n" + chk["stderr"]
        hints: List[str] = []
        if "undefined function" in combined_err:
            hints.append(
                "OPA rejected an undefined function name; use standard OPA built-ins "
                "(such as `object.union` or `object.union_n`) or plain JSON literals."
            )
        if "unexpected with keyword" in combined_err:
            hints.append(
                "In Rego, `with input as ...` cannot be nested inside function arguments like "
                "`count(deny with input as ...)`. Bind it on its own line first: "
                "`msgs := deny with input as ...` and then check `count(msgs) > 0`."
            )
        if "illegal negation of 'some'" in combined_err:
            hints.append(
                "In Rego, `not some x in ...` is invalid. Put the existential check in a helper rule "
                "(e.g. `has_allow_rule if { some r in ...; r.action == \"accept\" }`) and negate `not has_allow_rule`."
            )
        if "if keyword is required" in combined_err or "contains keyword is required" in combined_err or "expected rule value term" in combined_err:
            hints.append(
                "OPA 1.x enforces Rego v1 syntax: use `deny contains msg if { ... }`, "
                "`helper if { ... }`, and `test_case if { ... }`."
            )
        if hints:
            chk_block += "\nHints:\n" + "\n".join(f"- {h}" for h in hints)
        sections.append(chk_block)

    tst = checks["opa_test"]
    if not tst["passed"]:
        sections.append(
            f"### opa test -v (exit {tst['returncode']}, passed={tst['pass_count']}, failed={tst['fail_count']})\n"
            f"STDOUT:\n```\n{tst['stdout'].strip() or '(empty)'}\n```\n"
            f"STDERR:\n```\n{tst['stderr'].strip() or '(empty)'}\n```"
        )

    sections.append(
        "### Previous router_baseline.rego\n"
        f"```rego\n{prev_policy.strip()}\n```\n\n"
        "### Previous router_baseline_test.rego\n"
        f"```rego\n{prev_test.strip()}\n```\n\n"
        "Return ONLY the two complete corrected files using `### FILE: router_baseline.rego` and "
        "`### FILE: router_baseline_test.rego` with fenced ```rego blocks (no prose outside the blocks)."
    )
    return "\n\n".join(sections)


def print_round_summary(round_num: int, resp_meta: Dict[str, Any], checks: Dict[str, Any]) -> None:
    fmt_status = "PASS" if checks["opa_fmt"]["passed"] else "FAIL"
    chk_status = "PASS" if checks["opa_check"]["passed"] else "FAIL"
    tst = checks["opa_test"]
    tst_status = f"PASS ({tst['pass_count']}/{tst['test_count']})" if tst["passed"] else (
        f"FAIL ({tst['pass_count']} pass, {tst['fail_count']} fail)"
    )

    print(f"\n--- Round {round_num} ---")
    print(
        f"Model: {resp_meta['model']} | Latency: {resp_meta['latency_seconds']}s | "
        f"Tokens: {resp_meta['total_tokens']} (in={resp_meta['prompt_tokens']}, out={resp_meta['completion_tokens']})"
    )
    print(f"  opa fmt --diff : {fmt_status}")
    print(f"  opa check      : {chk_status}")
    print(f"  opa test -v    : {tst_status}")
    if checks["errors_summary"]:
        print("  OPA caught:")
        for item in checks["errors_summary"]:
            print(f"    - {item}")


def summarize_approved_files(policy_code: str, test_code: str) -> None:
    deny_rules = re.findall(r"(?m)^\s*deny\b.*", policy_code)
    test_names = re.findall(r"(?m)^\s*(test_[a-zA-Z0-9_]+)", test_code)
    print("\n============================================================")
    print("Generated Policy Summary (OPA fmt + check + test PASSED)")
    print("============================================================")
    print(f"Policy file : policy/{POLICY_FILENAME} ({len(policy_code.splitlines())} lines, {len(deny_rules)} deny rules)")
    print(f"Test file   : policy/{TEST_FILENAME} ({len(test_code.splitlines())} lines, {len(test_names)} unit tests)")
    if test_names:
        print("Unit tests  :")
        for t in test_names:
            print(f"  - {t}")
    print("============================================================")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(
        description="Generate and OPA-verify Rego router compliance policies using local LLM."
    )
    parser.add_argument("--baseline", default=str(REPO_ROOT / "docs" / "baseline.md"), help="Path to baseline.md")
    parser.add_argument("--samples", nargs="+", default=None, help="Sample normalized router JSON file(s)")
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "policy"), help="Output directory for approved .rego files")
    parser.add_argument("--opa-bin", default="opa", help="Path to opa binary")
    parser.add_argument("--env", default=None, help="Optional path to .env file")
    parser.add_argument("--max-rounds", type=int, default=5, help="Max LLM/OPA feedback rounds (default: 5)")
    parser.add_argument("--temperature", type=float, default=0.1, help="Sampling temperature (default: 0.1)")
    parser.add_argument("--log-file", default=None, help="Path for policygen_log.json (default: <out-dir>/policygen_log.json)")
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Skip interactive approval prompt (use ONLY for automated non-interactive verification)",
    )
    args = parser.parse_args()

    baseline_path = Path(args.baseline)
    if not baseline_path.is_file():
        sys.stderr.write(f"[ERROR] Baseline file not found: {baseline_path}\n")
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = Path(args.log_file) if args.log_file else (out_dir / "policygen_log.json")

    opa_version = get_opa_version(args.opa_bin)
    if opa_version == "not-installed":
        sys.stderr.write(f"[ERROR] OPA binary not found: {args.opa_bin}\n")
        return 1

    try:
        sample_paths = discover_samples(args.samples)
    except FileNotFoundError as exc:
        sys.stderr.write(f"[ERROR] {exc}\n")
        return 1

    try:
        client = LLMClient(env_path=args.env)
    except LLMClientError as exc:
        sys.stderr.write(f"[ERROR] {exc}\n")
        return 1

    baseline_text = baseline_path.read_text(encoding="utf-8")
    sample_pairs: List[Tuple[str, str]] = [
        (p.name, p.read_text(encoding="utf-8")) for p in sample_paths
    ]

    print("============================================================")
    print("AI-Assisted Policy Generation (OPA as the Judge)")
    print("============================================================")
    print(f"OPA version  : {opa_version}")
    print(f"LLM model    : {client.model} (endpoint/key redacted)")
    print(f"Baseline     : {baseline_path}")
    print(f"Samples      : {', '.join(str(p) for p in sample_paths)}")
    print(f"Max rounds   : {args.max_rounds}")

    system_prompt = build_system_prompt()
    round1_prompt = build_round1_user_prompt(baseline_text, sample_pairs)

    log_record: Dict[str, Any] = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "model": client.model,
        "opa_version": opa_version,
        "baseline_file": str(baseline_path),
        "sample_files": [str(p) for p in sample_paths],
        "max_rounds": args.max_rounds,
        "rounds_executed": 0,
        "succeeded": False,
        "approved": False,
        "approval_mode": "auto-approve" if args.auto_approve else "interactive",
        "rounds": [],
    }

    last_policy: str = ""
    last_test: str = ""
    last_checks: Optional[Dict[str, Any]] = None
    prior_summaries: List[str] = []
    succeeded = False

    with tempfile.TemporaryDirectory(prefix="opa_policygen_") as tmpdir_str:
        tmpdir = Path(tmpdir_str)

        for round_num in range(1, args.max_rounds + 1):
            if round_num == 1:
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": round1_prompt},
                ]
            else:
                feedback_prompt = build_feedback_user_prompt(
                    round_num=round_num,
                    prev_policy=last_policy,
                    prev_test=last_test,
                    checks=last_checks or {},
                    prior_summaries=prior_summaries,
                )
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": round1_prompt},
                    {"role": "user", "content": feedback_prompt},
                ]

            round_temp = min(0.35, round(args.temperature + 0.08 * (round_num - 1), 2))
            print(f"\n[Round {round_num}/{args.max_rounds}] Querying {client.model} (temp={round_temp})...")
            try:
                resp = client.chat(messages=messages, temperature=round_temp, max_tokens=6144)
            except LLMClientError as exc:
                err_msg = client.redact(str(exc))
                sys.stderr.write(f"[ERROR] Round {round_num} LLM call failed: {err_msg}\n")
                log_record["rounds"].append({
                    "round": round_num,
                    "llm_error": err_msg,
                    "all_passed": False,
                })
                log_record["rounds_executed"] = round_num
                break

            resp_meta = {
                "model": resp.model,
                "latency_seconds": resp.latency_seconds,
                "prompt_tokens": resp.prompt_tokens,
                "completion_tokens": resp.completion_tokens,
                "total_tokens": resp.total_tokens,
                "finish_reason": resp.finish_reason,
                "attempts": resp.attempts,
            }

            policy_code, test_code = extract_rego_files(resp.content)
            if not policy_code or not test_code:
                missing_files = []
                if not policy_code:
                    missing_files.append(POLICY_FILENAME)
                if not test_code:
                    missing_files.append(TEST_FILENAME)
                parse_err = f"Could not extract {', '.join(missing_files)} from model response"
                if resp.finish_reason == "length":
                    parse_err += " (response hit max_tokens length limit; make tests more concise using reusable fixtures)"
                print(f"  [WARN] {parse_err}")
                checks = {
                    "opa_fmt": {"passed": False, "returncode": -1, "stdout": "", "stderr": parse_err},
                    "opa_check": {"passed": False, "returncode": -1, "stdout": "", "stderr": parse_err},
                    "opa_test": {
                        "passed": False,
                        "returncode": -1,
                        "test_count": 0,
                        "pass_count": 0,
                        "fail_count": 0,
                        "stdout": "",
                        "stderr": parse_err,
                    },
                    "all_passed": False,
                    "errors_summary": [parse_err],
                }
            else:
                last_policy = policy_code
                last_test = test_code
                (tmpdir / POLICY_FILENAME).write_text(policy_code, encoding="utf-8")
                (tmpdir / TEST_FILENAME).write_text(test_code, encoding="utf-8")
                checks = run_opa_checks(args.opa_bin, tmpdir)

            # Redact all OPA output fields defensively
            for key in ("opa_fmt", "opa_check", "opa_test"):
                checks[key]["stdout"] = client.redact(checks[key]["stdout"])
                checks[key]["stderr"] = client.redact(checks[key]["stderr"])

            print_round_summary(round_num, resp_meta, checks)

            round_entry = {
                "round": round_num,
                "llm": resp_meta,
                "policy_lines": len(last_policy.splitlines()) if last_policy else 0,
                "test_lines": len(last_test.splitlines()) if last_test else 0,
                "checks": checks,
                "all_passed": checks["all_passed"],
                "errors_summary": checks["errors_summary"],
            }
            log_record["rounds"].append(round_entry)
            log_record["rounds_executed"] = round_num
            if policy_code and test_code:
                last_checks = checks
            elif last_checks is None:
                last_checks = checks

            if checks["all_passed"]:
                succeeded = True
                log_record["succeeded"] = True
                break

            prior_summaries.append(
                f"Round {round_num}: " + ("; ".join(checks["errors_summary"]) or "OPA checks failed")
            )

        if not succeeded:
            log_path.write_text(client.redact(json.dumps(log_record, indent=2) + "\n"), encoding="utf-8")
            sys.stderr.write(
                f"\n[FAILED] Policy generation did not pass all OPA checks within {args.max_rounds} rounds.\n"
                f"See detailed log: {log_path}\n"
            )
            return 1

        summarize_approved_files(last_policy, last_test)

        # Human approval gate
        approved = False
        if args.auto_approve:
            approved = True
            print("[AUTO-APPROVE] Accepting verified policies for automated verification run.")
        else:
            try:
                answer = input("Approve policies for compliance gate? [y/N]: ").strip().lower()
            except EOFError:
                answer = ""
            approved = answer in ("y", "yes")

        log_record["approved"] = approved

        if not approved:
            log_path.write_text(client.redact(json.dumps(log_record, indent=2) + "\n"), encoding="utf-8")
            print("[NOT APPROVED] Policies were NOT written to policy/. Review log at:", log_path)
            return 2

        # Write approved policies to output directory
        dest_policy = out_dir / POLICY_FILENAME
        dest_test = out_dir / TEST_FILENAME
        dest_policy.write_text(client.redact(last_policy), encoding="utf-8")
        dest_test.write_text(client.redact(last_test), encoding="utf-8")

        # Final post-write OPA sanity check on destination files
        final_checks = run_opa_checks(args.opa_bin, out_dir)
        log_record["final_verification"] = {
            "opa_fmt_passed": final_checks["opa_fmt"]["passed"],
            "opa_check_passed": final_checks["opa_check"]["passed"],
            "opa_test_passed": final_checks["opa_test"]["passed"],
            "test_count": final_checks["opa_test"]["test_count"],
            "pass_count": final_checks["opa_test"]["pass_count"],
        }
        log_path.write_text(client.redact(json.dumps(log_record, indent=2) + "\n"), encoding="utf-8")

        if not final_checks["all_passed"]:
            sys.stderr.write("[ERROR] Final verification on written policy files failed!\n")
            return 1

        print(f"\n[APPROVED] Wrote {dest_policy} and {dest_test}")
        print(f"[VERIFIED] opa fmt, opa check, and opa test ({final_checks['opa_test']['pass_count']} tests) PASSED.")
        print(f"[LOG]      Saved full round-by-round log to {log_path}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
