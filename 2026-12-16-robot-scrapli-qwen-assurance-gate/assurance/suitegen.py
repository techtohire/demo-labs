#!/usr/bin/env python3
"""Generate Robot Framework assurance suites from plain-English intents using local LLM.

Workflow:
1. Read `docs/intents.md`, `assurance/inventory.yaml`, and libdoc keyword specs
   from `assurance/NetKeywords.py`.
2. Ask `qwen4-35b-a3b` (via redacted `llm_client.py`) to generate:
   - `01_routing.robot`
   - `02_reachability.robot`
   - `03_management.robot`
3. Validate every round with `linter.py` (libdoc keyword/argument/device AST linter
   + `robot --dryrun`). Feed exact tooling errors back to the model for up to 4 rounds.
4. Record every round and every caught mistake in `assurance/suitegen_log.json`.
5. Show a clean summary/diff and prompt for human approval (`[y/N]: `) before
   writing the approved suites into `assurance/suites/`.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ASSURANCE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ASSURANCE_DIR.parent
if str(ASSURANCE_DIR) not in sys.path:
    sys.path.insert(0, str(ASSURANCE_DIR))

from linter import (  # noqa: E402
    DEFAULT_INVENTORY_PATH,
    DEFAULT_LIBDOC_JSON,
    DEFAULT_LIBRARY_PATH,
    SuiteValidationResult,
    export_libdoc_json,
    format_keyword_spec_for_llm,
    load_keyword_specs,
    load_valid_devices,
    validate_suite,
)
from llm_client import LLMClient, LLMClientError  # noqa: E402


EXPECTED_SUITES = (
    "01_routing.robot",
    "02_reachability.robot",
    "03_management.robot",
)

DEFAULT_INTENTS_PATH = REPO_ROOT / "docs" / "intents.md"
DEFAULT_SUITES_DIR = ASSURANCE_DIR / "suites"
DEFAULT_STAGING_DIR = ASSURANCE_DIR / ".staging"
DEFAULT_LOG_PATH = ASSURANCE_DIR / "suitegen_log.json"

SYSTEM_PROMPT = """You are a senior network automation engineer generating Robot Framework 7 test suites.
Follow EVERY rule strictly:
1. Output EXACTLY three files: `01_routing.robot`, `02_reachability.robot`, and `03_management.robot`.
2. Wrap each file using this exact format:
=== FILE: 01_routing.robot ===
```robotframework
<suite content>
```
=== FILE: 02_reachability.robot ===
```robotframework
<suite content>
```
=== FILE: 03_management.robot ===
```robotframework
<suite content>
```
3. In every file's `*** Settings ***`, import ONLY:
   `Library    ../NetKeywords.py`
   Do NOT import BuiltIn, SSHLibrary, OperatingSystem, Process, Collections, or any Resource/Variables file.
4. Use ONLY the exact keyword names and argument counts listed in the provided `NetKeywords.py` libdoc specification. Do NOT invent new keywords.
5. Do NOT create a `*** Keywords ***` section, do NOT use FOR/IF/TRY/WHILE loops, and do NOT use variable assignments.
6. Separate keywords and each argument with 4 spaces (`    `).
7. Cover EVERY plain-English intent in `docs/intents.md` with clear, descriptive test case names using ONLY valid device names from `inventory.yaml`.
8. Suite split:
   - `01_routing.robot`: OSPF adjacencies, eBGP peers + minimum prefix counts, and all expected routes on `vyos-r1`, `frr-core`, `vyos-r2`.
   - `02_reachability.robot`: Router loopback pings and `client1` far-side pings.
   - `03_management.robot`: Management-only SSH listening address checks on `vyos-r1`, `frr-core`, `vyos-r2`.
"""


def parse_generated_suites(raw_text: str) -> Dict[str, str]:
    """Extract the 3 named .robot suite blocks from model output."""
    suites: Dict[str, str] = {}

    # Primary format: === FILE: <name> === followed by optional fenced block
    marker_re = re.compile(
        r"===\s*FILE:\s*([A-Za-z0-9_.\-]+\.robot)\s*===\s*\n(.*?)(?=(?:\n===\s*FILE:)|\Z)",
        flags=re.DOTALL | re.IGNORECASE,
    )
    for match in marker_re.finditer(raw_text):
        fname = Path(match.group(1).strip()).name
        body = match.group(2).strip()
        fence = re.search(r"```[A-Za-z0-9_\-]*\s*\n(.*?)```", body, flags=re.DOTALL)
        content = fence.group(1).strip() if fence else body
        if content:
            suites[fname] = content + "\n"

    # Fallback format: heading like ### 01_routing.robot + fenced block
    if len(suites) < len(EXPECTED_SUITES):
        heading_re = re.compile(
            r"(?:#{1,4}|\*\*)\s*`?([0-9]{2}_[a-z]+\.robot)`?\s*(?:\*\*)?\s*\n+```[A-Za-z0-9_\-]*\s*\n(.*?)```",
            flags=re.DOTALL | re.IGNORECASE,
        )
        for match in heading_re.finditer(raw_text):
            fname = Path(match.group(1).strip()).name
            if fname not in suites:
                suites[fname] = match.group(2).strip() + "\n"

    return suites


def build_initial_user_prompt(intents_text: str, keyword_spec_text: str) -> str:
    return (
        "Generate the three Robot Framework assurance suites (`01_routing.robot`, "
        "`02_reachability.robot`, `03_management.robot`) covering every intent below.\n\n"
        "--- BEGIN NETWORK INTENTS (docs/intents.md) ---\n"
        f"{intents_text.strip()}\n"
        "--- END NETWORK INTENTS ---\n\n"
        "--- BEGIN LIBDOC KEYWORD SPEC ---\n"
        f"{keyword_spec_text.strip()}\n"
        "--- END LIBDOC KEYWORD SPEC ---\n\n"
        "Return ONLY the three `=== FILE: ... ===` fenced blocks with valid Robot Framework syntax."
    )


def build_feedback_prompt(
    error_lines: List[str],
    missing_files: List[str],
    keyword_spec_text: str,
) -> str:
    parts = [
        "Our deterministic Robot Framework linter and `robot --dryrun` rejected your previous output.",
        "Fix EVERY error listed below and regenerate ALL THREE complete files (`01_routing.robot`, `02_reachability.robot`, `03_management.robot`).",
        "",
        "EXACT TOOLING ERRORS TO FIX:",
    ]
    for mf in missing_files:
        parts.append(f"- [missing_file] Expected file '{mf}' was missing from output.")
    for line in error_lines:
        parts.append(f"- {line}")
    parts.extend(
        [
            "",
            "REMINDER OF ALLOWED KEYWORDS AND DEVICES:",
            keyword_spec_text.strip(),
            "",
            "Return ONLY the three `=== FILE: ... ===` fenced blocks. Every suite must use `Library    ../NetKeywords.py` and pass `robot --dryrun` with zero errors.",
        ]
    )
    return "\n".join(parts)


def validate_staging_suites(
    staging_dir: Path,
    suites: Dict[str, str],
    *,
    library_path: Path,
    inventory_path: Path,
) -> Tuple[bool, List[str], List[SuiteValidationResult]]:
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    specs = load_keyword_specs(library_path)
    valid_devices = load_valid_devices(inventory_path)

    missing_files: List[str] = []
    results: List[SuiteValidationResult] = []

    for fname in EXPECTED_SUITES:
        if fname not in suites:
            missing_files.append(fname)
            continue
        suite_path = staging_dir / fname
        suite_path.write_text(suites[fname], encoding="utf-8")
        res = validate_suite(
            suite_path,
            library_path=library_path,
            inventory_path=inventory_path,
            specs=specs,
            valid_devices=valid_devices,
            run_dryrun=True,
        )
        results.append(res)

    all_passed = (len(missing_files) == 0) and all(r.passed for r in results)
    return all_passed, missing_files, results


def summarize_mistakes(rounds_log: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Counter[str] = Counter()
    for entry in rounds_log:
        for _mf in entry.get("missing_files") or []:
            counts["missing_file"] += 1
        for vr in entry.get("validation_results") or []:
            for issue in vr.get("linter_issues") or []:
                counts[str(issue.get("category", "linter_error"))] += 1
            for _err in vr.get("dryrun_errors") or []:
                counts["dryrun_error"] += 1
    return dict(sorted(counts.items()))


def print_candidate_summary(
    suites: Dict[str, str],
    results: List[SuiteValidationResult],
    target_dir: Path,
) -> None:
    print("\n=== Generated Suite Summary (Validated by libdoc linter + robot --dryrun) ===")
    res_map = {Path(r.file).name: r for r in results}
    for fname in EXPECTED_SUITES:
        content = suites[fname]
        res = res_map[fname]
        print(f"\n--- {fname} ({res.test_count} tests, dryrun_rc={res.dryrun_rc}, status=PASS) ---")
        existing_path = target_dir / fname
        if existing_path.is_file():
            old_lines = existing_path.read_text(encoding="utf-8").splitlines(keepends=True)
            new_lines = content.splitlines(keepends=True)
            diff = list(
                difflib.unified_diff(
                    old_lines,
                    new_lines,
                    fromfile=f"existing/{fname}",
                    tofile=f"generated/{fname}",
                    n=2,
                )
            )
            if diff:
                print("".join(diff).rstrip())
            else:
                print("(No diff vs existing suite)")
        else:
            print(content.rstrip())


def prompt_human_approval(target_dir: Path, auto_yes: bool) -> bool:
    if auto_yes:
        print(f"\n[suitegen] --yes supplied; writing approved suites to {target_dir}/")
        return True
    try:
        answer = input(f"\nApprove and write suites to {target_dir}/? [y/N]: ").strip().lower()
    except EOFError:
        return False
    return answer in ("y", "yes")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate and validate Robot Framework suites from docs/intents.md via local LLM."
    )
    parser.add_argument("--intents", default=str(DEFAULT_INTENTS_PATH), help="Path to intents markdown.")
    parser.add_argument("--library", default=str(DEFAULT_LIBRARY_PATH), help="Path to NetKeywords.py.")
    parser.add_argument("--inventory", default=str(DEFAULT_INVENTORY_PATH), help="Path to inventory.yaml.")
    parser.add_argument("--suites-dir", default=str(DEFAULT_SUITES_DIR), help="Output directory for approved suites.")
    parser.add_argument("--log-out", default=str(DEFAULT_LOG_PATH), help="Path to write suitegen_log.json.")
    parser.add_argument("--env", default=None, help="Optional explicit path to .env file.")
    parser.add_argument("--max-rounds", type=int, default=4, help="Max LLM generation/fix rounds (default: 4).")
    parser.add_argument("--max-tokens", type=int, default=2800, help="Max tokens per LLM call (default: 2800).")
    parser.add_argument("--timeout", type=int, default=240, help="Per-call LLM timeout seconds (default: 240).")
    parser.add_argument("--yes", action="store_true", help="Skip interactive [y/N] prompt (for non-interactive re-runs).")
    parser.add_argument("--keep-staging", action="store_true", help="Keep assurance/.staging after exit.")
    args = parser.parse_args()

    intents_path = Path(args.intents)
    library_path = Path(args.library)
    inventory_path = Path(args.inventory)
    suites_dir = Path(args.suites_dir)
    log_path = Path(args.log_out)

    if not intents_path.is_file():
        print(f"[suitegen] ERROR: Intents file not found: {intents_path}", file=sys.stderr)
        return 1

    intents_text = intents_path.read_text(encoding="utf-8")
    specs = load_keyword_specs(library_path)
    export_libdoc_json(library_path, DEFAULT_LIBDOC_JSON)
    keyword_spec_text = format_keyword_spec_for_llm(specs, inventory_path)

    try:
        client = LLMClient(env_path=args.env, timeout=args.timeout)
    except LLMClientError as exc:
        print(f"[suitegen] ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"=== Robot Framework Suite Generator (model={client.config.model}, max_rounds={args.max_rounds}) ===")
    print(f"Intents source : {intents_path}")
    print(f"Keyword library: {library_path} ({len(specs)} keywords exported via libdoc)")

    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_initial_user_prompt(intents_text, keyword_spec_text)},
    ]

    rounds_log: List[Dict[str, Any]] = []
    final_suites: Dict[str, str] = {}
    final_results: List[SuiteValidationResult] = []
    final_passed = False

    for round_num in range(1, max(1, args.max_rounds) + 1):
        print(f"\n[Round {round_num}/{args.max_rounds}] Calling local LLM ({client.config.model})...")
        try:
            resp = client.chat(
                messages,
                max_tokens=args.max_tokens,
                temperature=0.1,
                timeout=args.timeout,
            )
        except LLMClientError as exc:
            print(f"[suitegen] ERROR in round {round_num}: {exc}", file=sys.stderr)
            rounds_log.append(
                {
                    "round": round_num,
                    "error": client.redact(str(exc)),
                    "passed": False,
                }
            )
            break

        print(
            f"[Round {round_num}] Received response in {resp.elapsed_seconds}s "
            f"(attempts={resp.attempts}, finish_reason={resp.finish_reason})."
        )

        parsed_suites = parse_generated_suites(resp.content)
        passed, missing_files, results = validate_staging_suites(
            DEFAULT_STAGING_DIR,
            parsed_suites,
            library_path=library_path,
            inventory_path=inventory_path,
        )

        error_lines: List[str] = []
        for res in results:
            error_lines.extend(res.all_error_lines())

        round_entry = {
            "round": round_num,
            "model": resp.model,
            "elapsed_seconds": resp.elapsed_seconds,
            "attempts": resp.attempts,
            "finish_reason": resp.finish_reason,
            "usage": resp.usage,
            "parsed_files": sorted(parsed_suites.keys()),
            "missing_files": missing_files,
            "validation_results": [r.to_dict() for r in results],
            "error_lines": error_lines,
            "passed": passed,
            "raw_output": resp.content,
        }
        rounds_log.append(round_entry)

        if passed:
            print(f"[Round {round_num}] PASS: All 3 suites passed libdoc linter AND `robot --dryrun`!")
            final_suites = parsed_suites
            final_results = results
            final_passed = True
            break

        print(
            f"[Round {round_num}] FAIL: Tooling caught {len(missing_files) + len(error_lines)} issue(s):"
        )
        for mf in missing_files:
            print(f"  - [missing_file] {mf}")
        for err in error_lines:
            print(f"  - {err}")

        if round_num < args.max_rounds:
            # Keep conversation compact: system + initial user + last assistant + feedback
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_initial_user_prompt(intents_text, keyword_spec_text)},
                {"role": "assistant", "content": resp.content},
                {
                    "role": "user",
                    "content": build_feedback_prompt(
                        error_lines, missing_files, keyword_spec_text
                    ),
                },
            ]

    mistakes_by_category = summarize_mistakes(rounds_log)
    approved = False
    written_files: List[str] = []

    if final_passed:
        print_candidate_summary(final_suites, final_results, suites_dir)
        approved = prompt_human_approval(suites_dir, auto_yes=args.yes)
        if approved:
            suites_dir.mkdir(parents=True, exist_ok=True)
            for fname in EXPECTED_SUITES:
                dest = suites_dir / fname
                dest.write_text(final_suites[fname], encoding="utf-8")
                written_files.append(str(dest))
            print(f"[suitegen] APPROVED: Wrote {len(written_files)} suites to {suites_dir}/")
        else:
            print("[suitegen] DECLINED: Suites were NOT written to assurance/suites/.")
    else:
        print(
            f"\n[suitegen] FAILED: Model did not produce clean suites within {args.max_rounds} round(s).",
            file=sys.stderr,
        )

    log_payload = client.redact_data(
        {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "model": client.config.model,
            "intents_file": str(intents_path),
            "library_file": str(library_path),
            "max_rounds": args.max_rounds,
            "rounds_executed": len(rounds_log),
            "final_passed": final_passed,
            "approved_by_human": approved,
            "written_files": written_files,
            "total_mistakes_caught": sum(mistakes_by_category.values()),
            "mistakes_by_category": mistakes_by_category,
            "rounds": rounds_log,
        }
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(log_payload, indent=2) + "\n", encoding="utf-8")
    print(f"[suitegen] Recorded generation log to {log_path}")

    if not args.keep_staging and DEFAULT_STAGING_DIR.exists():
        shutil.rmtree(DEFAULT_STAGING_DIR, ignore_errors=True)

    return 0 if (final_passed and approved) else (2 if final_passed and not approved else 1)


if __name__ == "__main__":
    sys.exit(main())
