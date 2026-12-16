#!/usr/bin/env python3
"""Live Test 1: Tooling-as-Judge (linter + robot --dryrun) and Honest LLM Evaluation.

Runs on the `ci` node inside `/home/netops/rf-lab/.venv` and evaluates:
  1A. Deterministic negative validation of `assurance/linter.py` + `robot --dryrun`
      against synthetic broken suites (invented keyword, wrong argument count,
      invalid library, invalid device, and syntax/empty-test error), plus positive
      validation of the committed `assurance/suites/`.
  1B. Live UNGUIDED probe against `qwen4-35b-a3b`: ask the model to translate
      `docs/intents.md` into a Robot Framework test suite WITHOUT giving it the
      `NetKeywords.py` libdoc catalog, then run `linter.py` + `robot --dryrun`
      on the model's real output so every genuine LLM mistake is recorded verbatim.
  1C. Live LIBDOC-GUIDED `assurance/suitegen.py` runs (into scratch output dirs so
      committed `assurance/suites/` and `assurance/suitegen_log.json` stay intact):
        - Run 1: answers `n` at `[y/N]: ` to prove human-approval rejection (rc=2, no files written).
        - Run 2: answers `y` at `[y/N]: ` to prove human-approval acceptance (rc=0, 3 suites written
                 and validated by `linter.py` + `robot --dryrun`).

Security:
  - Loads `.env` only via `LLMClient` (which redacts all secrets/URLs/hostnames).
  - Never prints, echoes, or writes raw LLM URLs or API keys.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
ASSURANCE_DIR = REPO_ROOT / "assurance"
if str(ASSURANCE_DIR) not in sys.path:
    sys.path.insert(0, str(ASSURANCE_DIR))

from linter import (  # noqa: E402
    DEFAULT_INVENTORY_PATH,
    DEFAULT_LIBRARY_PATH,
    load_keyword_specs,
    load_valid_devices,
    validate_suite,
)
from llm_client import LLMClient, LLMClientError  # noqa: E402


UNGUIDED_SYSTEM_PROMPT = (
    "You are a network automation engineer. Turn the plain-English network intents "
    "into a Robot Framework test suite. Return a single ```robotframework ... ``` code block."
)


def extract_robot_block(raw_text: str) -> str:
    """Extract the first fenced code block from LLM output, or return raw text."""
    fence = re.search(r"```[A-Za-z0-9_\-]*\s*\n(.*?)```", raw_text, flags=re.DOTALL)
    if fence:
        return fence.group(1).strip() + "\n"
    return raw_text.strip() + "\n"


def run_cmd(
    cmd: List[str],
    *,
    cwd: Path,
    stdin_text: str | None = None,
    timeout: int = 420,
    redact_fn=None,
) -> Dict[str, Any]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        input=stdin_text,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )
    stdout = redact_fn(proc.stdout) if redact_fn else proc.stdout
    stderr = redact_fn(proc.stderr) if redact_fn else proc.stderr
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
    }


def part_1a_negative_linter_checks(
    scratch_dir: Path,
    library_path: Path,
    inventory_path: Path,
    committed_suites_dir: Path,
    redact_fn,
) -> Dict[str, Any]:
    """Create 5 deliberately defective suites and verify linter.py + --dryrun catch all."""
    neg_dir = scratch_dir / "negative_suites"
    if neg_dir.exists():
        shutil.rmtree(neg_dir)
    neg_dir.mkdir(parents=True, exist_ok=True)

    # Note: linter.py resolves `../NetKeywords.py` relative to suite directory for dryrun,
    # and we also pass `--pythonpath assurance` inside run_robot_dryrun. Using `NetKeywords.py`
    # or `../NetKeywords.py` works when `--pythonpath` includes assurance; linter accepts both.
    cases: List[Tuple[str, str, str]] = [
        (
            "01_invented_keyword.robot",
            "invented_keyword",
            (
                "*** Settings ***\n"
                "Library    NetKeywords.py\n\n"
                "*** Test Cases ***\n"
                "Invented BGP Keyword Test\n"
                "    Verify BGP Session Is Healthy    frr-core    10.23.0.2\n"
            ),
        ),
        (
            "02_wrong_arg_count.robot",
            "wrong_arg_count",
            (
                "*** Settings ***\n"
                "Library    NetKeywords.py\n\n"
                "*** Test Cases ***\n"
                "Missing Required Arguments Test\n"
                "    BGP Peer Should Be Established With Min Prefixes    frr-core\n\n"
                "Too Many Arguments Test\n"
                "    OSPF Neighbor Should Be Full    vyos-r1    10.255.0.2    extra_arg\n"
            ),
        ),
        (
            "03_invalid_library.robot",
            "invalid_library",
            (
                "*** Settings ***\n"
                "Library    SSHLibrary\n"
                "Library    NetKeywords.py\n\n"
                "*** Test Cases ***\n"
                "Valid Keyword With Disallowed Library\n"
                "    OSPF Neighbor Should Be Full    vyos-r1    10.255.0.2\n"
            ),
        ),
        (
            "04_invalid_device.robot",
            "invalid_device",
            (
                "*** Settings ***\n"
                "Library    NetKeywords.py\n\n"
                "*** Test Cases ***\n"
                "Unknown Router Name Test\n"
                "    OSPF Neighbor Should Be Full    vyos-r99    10.255.0.2\n"
            ),
        ),
        (
            "05_syntax_and_dryrun_error.robot",
            "syntax_error",
            (
                "*** Settings ***\n"
                "Library    NetKeywords.py\n\n"
                "*** Unknown Section ***\n"
                "Bogus Line\n\n"
                "*** Test Cases ***\n"
                "Empty Test Case Should Fail Dryrun\n"
            ),
        ),
    ]

    linter_py = ASSURANCE_DIR / "linter.py"
    case_results: List[Dict[str, Any]] = []
    all_rejected = True

    print("=== [Test 1A] Negative Linter + robot --dryrun Checks ===")
    for fname, expected_cat, content in cases:
        fpath = neg_dir / fname
        fpath.write_text(content, encoding="utf-8")

        cli = run_cmd(
            [
                sys.executable,
                str(linter_py),
                "--library",
                str(library_path),
                "--inventory",
                str(inventory_path),
                "--json",
                str(fpath),
            ],
            cwd=REPO_ROOT,
            redact_fn=redact_fn,
        )
        parsed = json.loads(cli["stdout"])[0] if cli["stdout"].strip().startswith("[") else {}
        categories = sorted({i["category"] for i in parsed.get("linter_issues", [])})
        caught = (cli["returncode"] != 0) and (not parsed.get("passed", True))
        if not caught:
            all_rejected = False
        entry = {
            "file": fname,
            "expected_category": expected_cat,
            "cli_returncode": cli["returncode"],
            "passed": parsed.get("passed"),
            "dryrun_rc": parsed.get("dryrun_rc"),
            "caught_categories": categories,
            "linter_issues": parsed.get("linter_issues", []),
            "dryrun_errors": parsed.get("dryrun_errors", []),
            "caught": caught,
        }
        case_results.append(entry)
        print(
            f"  [{ 'CAUGHT' if caught else 'MISSED' }] {fname}: "
            f"rc={cli['returncode']} dryrun_rc={entry['dryrun_rc']} "
            f"categories={categories} issues={len(entry['linter_issues'])} "
            f"dryrun_errors={len(entry['dryrun_errors'])}"
        )

    # Also verify committed suites pass cleanly
    print("\n=== [Test 1A-pos] Positive Linter Check on Committed assurance/suites/ ===")
    pos_cli = run_cmd(
        [
            sys.executable,
            str(linter_py),
            "--library",
            str(library_path),
            "--inventory",
            str(inventory_path),
            "--json",
            str(committed_suites_dir),
        ],
        cwd=REPO_ROOT,
        redact_fn=redact_fn,
    )
    pos_parsed = json.loads(pos_cli["stdout"]) if pos_cli["stdout"].strip().startswith("[") else []
    total_tests = sum(r.get("test_count", 0) for r in pos_parsed)
    all_committed_pass = (pos_cli["returncode"] == 0) and all(r.get("passed") for r in pos_parsed)
    print(
        f"  Committed suites: rc={pos_cli['returncode']} suites={len(pos_parsed)} "
        f"total_tests={total_tests} all_passed={all_committed_pass}"
    )

    return {
        "all_negative_cases_caught": all_rejected,
        "negative_cases": case_results,
        "committed_suites_check": {
            "returncode": pos_cli["returncode"],
            "all_passed": all_committed_pass,
            "suite_count": len(pos_parsed),
            "total_tests": total_tests,
            "results": pos_parsed,
        },
    }


def part_1b_unguided_llm_probe(
    client: LLMClient,
    intents_path: Path,
    library_path: Path,
    inventory_path: Path,
    results_dir: Path,
) -> Dict[str, Any]:
    """Ask qwen4-35b-a3b to turn docs/intents.md into a Robot suite WITHOUT libdoc."""
    print("\n=== [Test 1B] Live Unguided LLM Probe (WITHOUT NetKeywords.py libdoc) ===")
    intents_text = intents_path.read_text(encoding="utf-8")
    user_prompt = (
        "Convert the following plain-English network intents into a Robot Framework "
        "test suite that verifies all intents against vyos-r1, frr-core, vyos-r2, and client1.\n\n"
        f"{intents_text.strip()}\n\n"
        "Return ONLY a single ```robotframework ... ``` code block."
    )

    resp = client.chat(
        [
            {"role": "system", "content": UNGUIDED_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=2400,
        temperature=0.1,
        timeout=240,
    )
    suite_text = client.redact(extract_robot_block(resp.content))
    unguided_path = results_dir / "unguided_suite.robot"
    unguided_path.parent.mkdir(parents=True, exist_ok=True)
    unguided_path.write_text(suite_text, encoding="utf-8")

    specs = load_keyword_specs(library_path)
    valid_devices = load_valid_devices(inventory_path)
    val = validate_suite(
        unguided_path,
        library_path=library_path,
        inventory_path=inventory_path,
        specs=specs,
        valid_devices=valid_devices,
        run_dryrun=True,
    )

    cat_counts = Counter(i.category for i in val.linter_issues)
    if val.dryrun_errors:
        cat_counts["dryrun_error"] += len(val.dryrun_errors)

    print(
        f"  Model: {resp.model} | elapsed={resp.elapsed_seconds}s | attempts={resp.attempts} "
        f"| finish_reason={resp.finish_reason} | usage={resp.usage}"
    )
    print(
        f"  Tooling verdict: passed={val.passed} | tests_parsed={val.test_count} "
        f"| linter_issues={len(val.linter_issues)} | dryrun_rc={val.dryrun_rc} "
        f"| dryrun_errors={len(val.dryrun_errors)}"
    )
    print(f"  Mistakes by category: {dict(sorted(cat_counts.items()))}")
    for line in val.all_error_lines()[:25]:
        print(f"    - {line}")
    if len(val.all_error_lines()) > 25:
        print(f"    ... ({len(val.all_error_lines()) - 25} more error lines recorded in JSON)")

    return {
        "model": resp.model,
        "elapsed_seconds": resp.elapsed_seconds,
        "attempts": resp.attempts,
        "finish_reason": resp.finish_reason,
        "usage": resp.usage,
        "saved_suite_path": str(unguided_path),
        "validation": val.to_dict(),
        "total_issues_caught": len(val.linter_issues) + len(val.dryrun_errors),
        "mistakes_by_category": dict(sorted(cat_counts.items())),
        "all_error_lines": val.all_error_lines(),
    }


def part_1c_guided_suitegen(
    scratch_dir: Path,
    intents_path: Path,
    library_path: Path,
    inventory_path: Path,
    results_dir: Path,
    redact_fn,
) -> Dict[str, Any]:
    """Run real assurance/suitegen.py twice into scratch dirs: reject ('n') then approve ('y')."""
    suitegen_py = ASSURANCE_DIR / "suitegen.py"
    linter_py = ASSURANCE_DIR / "linter.py"

    # 1) Reject path ('n\n')
    print("\n=== [Test 1C-reject] Live Libdoc-Guided suitegen.py with Human Rejection ('n') ===")
    rej_dir = scratch_dir / "suitegen_rejected"
    if rej_dir.exists():
        shutil.rmtree(rej_dir)
    rej_suites_dir = rej_dir / "suites"
    rej_log = results_dir / "suitegen_reject_log.json"

    rej_cli = run_cmd(
        [
            sys.executable,
            str(suitegen_py),
            "--intents",
            str(intents_path),
            "--library",
            str(library_path),
            "--inventory",
            str(inventory_path),
            "--suites-dir",
            str(rej_suites_dir),
            "--log-out",
            str(rej_log),
        ],
        cwd=REPO_ROOT,
        stdin_text="n\n",
        timeout=600,
        redact_fn=redact_fn,
    )
    rej_written = sorted(p.name for p in rej_suites_dir.glob("*.robot")) if rej_suites_dir.is_dir() else []
    rej_log_data = json.loads(rej_log.read_text(encoding="utf-8")) if rej_log.is_file() else {}
    print(
        f"  Reject run: rc={rej_cli['returncode']} (expected 2) | "
        f"rounds={rej_log_data.get('rounds_executed')} | "
        f"final_passed={rej_log_data.get('final_passed')} | "
        f"approved={rej_log_data.get('approved_by_human')} | "
        f"written_files={rej_written}"
    )
    for r in rej_log_data.get("rounds", []):
        print(
            f"    Round {r.get('round')}: elapsed={r.get('elapsed_seconds')}s "
            f"passed={r.get('passed')} errors={len(r.get('error_lines', []))} "
            f"usage={r.get('usage')}"
        )

    # 2) Approve path ('y\n')
    print("\n=== [Test 1C-approve] Live Libdoc-Guided suitegen.py with Human Approval ('y') ===")
    app_dir = scratch_dir / "suitegen_approved"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    app_suites_dir = app_dir / "suites"
    app_log = results_dir / "suitegen_approve_log.json"

    app_cli = run_cmd(
        [
            sys.executable,
            str(suitegen_py),
            "--intents",
            str(intents_path),
            "--library",
            str(library_path),
            "--inventory",
            str(inventory_path),
            "--suites-dir",
            str(app_suites_dir),
            "--log-out",
            str(app_log),
        ],
        cwd=REPO_ROOT,
        stdin_text="y\n",
        timeout=600,
        redact_fn=redact_fn,
    )
    app_written = sorted(p.name for p in app_suites_dir.glob("*.robot")) if app_suites_dir.is_dir() else []
    app_log_data = json.loads(app_log.read_text(encoding="utf-8")) if app_log.is_file() else {}

    # Copy approved scratch suites into results_dir/suitegen_approved_suites for inspection
    saved_approved_dir = results_dir / "suitegen_approved_suites"
    if saved_approved_dir.exists():
        shutil.rmtree(saved_approved_dir)
    if app_suites_dir.is_dir():
        shutil.copytree(app_suites_dir, saved_approved_dir)

    # Re-lint approved scratch suites explicitly (copy NetKeywords.py sibling link in scratch parent)
    if app_suites_dir.is_dir():
        nk_link = app_dir / "NetKeywords.py"
        if not nk_link.exists():
            nk_link.symlink_to(library_path)
    app_lint_cli = run_cmd(
        [
            sys.executable,
            str(linter_py),
            "--library",
            str(library_path),
            "--inventory",
            str(inventory_path),
            "--json",
            str(app_suites_dir),
        ],
        cwd=REPO_ROOT,
        redact_fn=redact_fn,
    )
    app_lint_parsed = (
        json.loads(app_lint_cli["stdout"])
        if app_lint_cli["stdout"].strip().startswith("[")
        else []
    )
    app_total_tests = sum(r.get("test_count", 0) for r in app_lint_parsed)

    print(
        f"  Approve run: rc={app_cli['returncode']} (expected 0) | "
        f"rounds={app_log_data.get('rounds_executed')} | "
        f"final_passed={app_log_data.get('final_passed')} | "
        f"approved={app_log_data.get('approved_by_human')} | "
        f"written_files={app_written} | lint_rc={app_lint_cli['returncode']} "
        f"| generated_tests={app_total_tests}"
    )
    for r in app_log_data.get("rounds", []):
        print(
            f"    Round {r.get('round')}: elapsed={r.get('elapsed_seconds')}s "
            f"passed={r.get('passed')} errors={len(r.get('error_lines', []))} "
            f"usage={r.get('usage')}"
        )

    def _summarize_log(d: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "rounds_executed": d.get("rounds_executed"),
            "final_passed": d.get("final_passed"),
            "approved_by_human": d.get("approved_by_human"),
            "total_mistakes_caught": d.get("total_mistakes_caught"),
            "mistakes_by_category": d.get("mistakes_by_category"),
            "rounds": [
                {
                    "round": r.get("round"),
                    "elapsed_seconds": r.get("elapsed_seconds"),
                    "attempts": r.get("attempts"),
                    "finish_reason": r.get("finish_reason"),
                    "usage": r.get("usage"),
                    "passed": r.get("passed"),
                    "parsed_files": r.get("parsed_files"),
                    "missing_files": r.get("missing_files"),
                    "error_count": len(r.get("error_lines") or []),
                    "error_lines": r.get("error_lines") or [],
                    "test_counts": {
                        Path(vr["file"]).name: vr.get("test_count", 0)
                        for vr in (r.get("validation_results") or [])
                    },
                }
                for r in (d.get("rounds") or [])
            ],
        }

    return {
        "reject_run": {
            "returncode": rej_cli["returncode"],
            "prompt_seen": "[y/N]:" in rej_cli["stdout"],
            "declined_message_seen": "DECLINED" in rej_cli["stdout"],
            "written_files": rej_written,
            "log_file": str(rej_log),
            "summary": _summarize_log(rej_log_data),
        },
        "approve_run": {
            "returncode": app_cli["returncode"],
            "prompt_seen": "[y/N]:" in app_cli["stdout"],
            "approved_message_seen": "APPROVED" in app_cli["stdout"],
            "written_files": app_written,
            "saved_suites_dir": str(saved_approved_dir),
            "post_lint_returncode": app_lint_cli["returncode"],
            "post_lint_total_tests": app_total_tests,
            "log_file": str(app_log),
            "summary": _summarize_log(app_log_data),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run live Test 1: linter negative validation + unguided vs libdoc-guided LLM evaluation."
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=SCRIPT_DIR / "results",
        help="Directory to write llm_eval.json and artifacts.",
    )
    parser.add_argument(
        "--scratch-dir",
        type=Path,
        default=Path("/tmp/rf-test1-scratch"),
        help="Scratch directory for temporary suites (never touches committed assurance/suites/).",
    )
    parser.add_argument("--env", default=None, help="Optional explicit path to .env file.")
    args = parser.parse_args()

    results_dir = args.results_dir.resolve()
    results_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir = args.scratch_dir.resolve()
    scratch_dir.mkdir(parents=True, exist_ok=True)

    intents_path = REPO_ROOT / "docs" / "intents.md"
    library_path = DEFAULT_LIBRARY_PATH
    inventory_path = DEFAULT_INVENTORY_PATH
    committed_suites_dir = ASSURANCE_DIR / "suites"

    try:
        client = LLMClient(env_path=args.env, timeout=240)
    except LLMClientError as exc:
        print(f"[test_linter_and_llm] ERROR loading LLM client: {exc}", file=sys.stderr)
        return 1

    health = client.check_health()
    print(
        f"=== LLM Health Check: status={health['status']} model={health['configured_model']} "
        f"available={health['available_models']} elapsed={health['elapsed_seconds']}s ==="
    )

    part_1a = part_1a_negative_linter_checks(
        scratch_dir=scratch_dir,
        library_path=library_path,
        inventory_path=inventory_path,
        committed_suites_dir=committed_suites_dir,
        redact_fn=client.redact,
    )
    part_1b = part_1b_unguided_llm_probe(
        client=client,
        intents_path=intents_path,
        library_path=library_path,
        inventory_path=inventory_path,
        results_dir=results_dir,
    )
    part_1c = part_1c_guided_suitegen(
        scratch_dir=scratch_dir,
        intents_path=intents_path,
        library_path=library_path,
        inventory_path=inventory_path,
        results_dir=results_dir,
        redact_fn=client.redact,
    )

    overall_ok = (
        part_1a["all_negative_cases_caught"]
        and part_1a["committed_suites_check"]["all_passed"]
        and (part_1b["validation"]["passed"] is False)
        and (part_1c["reject_run"]["returncode"] == 2)
        and (len(part_1c["reject_run"]["written_files"]) == 0)
        and (part_1c["approve_run"]["returncode"] == 0)
        and (len(part_1c["approve_run"]["written_files"]) == 3)
        and (part_1c["approve_run"]["post_lint_returncode"] == 0)
    )

    report = client.redact_data(
        {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "model": client.config.model,
            "llm_health": health,
            "overall_passed": overall_ok,
            "part_1a_linter_validation": part_1a,
            "part_1b_unguided_llm_probe": part_1b,
            "part_1c_guided_suitegen": part_1c,
        }
    )

    out_json = results_dir / "llm_eval.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n=== Test 1 Complete: overall_passed={overall_ok} | saved -> {out_json} ===")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
