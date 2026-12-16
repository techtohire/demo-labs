#!/usr/bin/env python3
"""Explain Robot Framework assurance failures from output.xml in plain English.

Reads Robot Framework `output.xml` via `robot.api.ExecutionResult`, optionally
correlates with the pushed `git diff`, and asks the local LLM (`qwen4-35b-a3b`)
to report:
  1. Which network intent(s) broke
  2. Likely root cause
  3. Proposed fix (advisory only — NEVER applied automatically)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from robot.api import ExecutionResult, ResultVisitor

ASSURANCE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ASSURANCE_DIR.parent
if str(ASSURANCE_DIR) not in sys.path:
    sys.path.insert(0, str(ASSURANCE_DIR))

from llm_client import LLMClient, LLMClientError  # noqa: E402


DEFAULT_INTENTS_PATH = REPO_ROOT / "docs" / "intents.md"

SYSTEM_PROMPT = """You are a senior network reliability engineer analyzing a failed Robot Framework network assurance run.
Be concise, factual, and base every statement strictly on the provided Robot Framework `output.xml` failures and optional config diff.
NEVER claim to apply any fix; your output is advisory only (auto-rollback is handled by the deterministic CI pipeline).

Format your response in clean plain-English Markdown with EXACTLY these three headings:
## Broken Intents
- Bullet list naming each broken network intent, affected device(s), and observed failure symptom.

## Likely Root Cause
- Concise root-cause diagnosis tying the failed Robot checks directly to the configuration change or device state.

## Proposed Fix (Advisory Only)
- Exact configuration change the operator should review and push to fix the issue cleanly (note explicitly that no automated fix is applied by the LLM).
"""


class _FailureCollector(ResultVisitor):
    def __init__(self) -> None:
        self.total_tests = 0
        self.passed_tests = 0
        self.failed_tests = 0
        self.failures: List[Dict[str, Any]] = []

    def visit_test(self, test: Any) -> None:
        self.total_tests += 1
        if test.passed:
            self.passed_tests += 1
            return
        self.failed_tests += 1
        failed_kws: List[Dict[str, Any]] = []
        for item in getattr(test, "body", ()):
            if getattr(item, "type", "") == "KEYWORD" and getattr(item, "failed", False):
                msg_lines = [
                    str(m.message).strip()
                    for m in getattr(item, "messages", ())
                    if str(getattr(m, "level", "")).upper() in ("FAIL", "ERROR", "WARN")
                ]
                failed_kws.append(
                    {
                        "name": str(getattr(item, "name", "")),
                        "args": [str(a) for a in getattr(item, "args", ())],
                        "status": str(getattr(item, "status", "FAIL")),
                        "messages": msg_lines[:5],
                    }
                )
        self.failures.append(
            {
                "suite": str(getattr(test.parent, "longname", "") or getattr(test.parent, "name", "")),
                "test": str(test.name),
                "message": str(test.message or "").strip(),
                "failed_keywords": failed_kws,
            }
        )


def extract_failures(output_xml: Path) -> Dict[str, Any]:
    result = ExecutionResult(str(output_xml))
    collector = _FailureCollector()
    result.visit(collector)
    return {
        "output_xml": str(output_xml),
        "total_tests": collector.total_tests,
        "passed_tests": collector.passed_tests,
        "failed_tests": collector.failed_tests,
        "failures": collector.failures,
    }


def build_explainer_prompt(
    summary: Dict[str, Any],
    intents_text: str,
    diff_text: str,
) -> str:
    lines: List[str] = [
        f"Robot Framework assurance run summary: {summary['passed_tests']}/{summary['total_tests']} passed, "
        f"{summary['failed_tests']} FAILED.",
        "",
        "FAILED TESTS FROM output.xml:",
    ]
    for idx, fail in enumerate(summary["failures"], start=1):
        lines.append(f"{idx}. [{fail['suite']}] {fail['test']}")
        for kw in fail["failed_keywords"]:
            arg_str = ", ".join(kw["args"])
            lines.append(f"   Keyword: {kw['name']}({arg_str})")
        msg = fail["message"]
        if len(msg) > 600:
            msg = msg[:600] + " ...[truncated]"
        lines.append(f"   Failure: {msg}")

    if diff_text.strip():
        trimmed_diff = diff_text.strip()
        if len(trimmed_diff) > 6000:
            trimmed_diff = trimmed_diff[:6000] + "\n...[diff truncated]"
        lines.extend(
            [
                "",
                "CONFIGURATION DIFF THAT TRIGGERED THIS RUN:",
                "```diff",
                trimmed_diff,
                "```",
            ]
        )

    if intents_text.strip():
        lines.extend(
            [
                "",
                "REFERENCE NETWORK INTENTS (docs/intents.md):",
                intents_text.strip(),
            ]
        )

    return "\n".join(lines)


def write_reports(
    report_out: Optional[Path],
    json_out: Optional[Path],
    markdown_body: str,
    json_payload: Dict[str, Any],
) -> None:
    if report_out is not None:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        if report_out.suffix.lower() == ".json":
            report_out.write_text(json.dumps(json_payload, indent=2) + "\n", encoding="utf-8")
        else:
            report_out.write_text(markdown_body.rstrip() + "\n", encoding="utf-8")
            if json_out is None:
                sibling_json = report_out.with_suffix(".json")
                sibling_json.write_text(
                    json.dumps(json_payload, indent=2) + "\n", encoding="utf-8"
                )
    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(json_payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Explain Robot Framework output.xml failures in plain English via local LLM."
    )
    parser.add_argument("--output-xml", required=True, help="Path to Robot Framework output.xml.")
    parser.add_argument("--diff-file", default=None, help="Optional path to git diff of the pushed change.")
    parser.add_argument("--intents-file", default=str(DEFAULT_INTENTS_PATH), help="Optional path to docs/intents.md.")
    parser.add_argument("--report-out", default=None, help="Optional path to write Markdown (or JSON) report.")
    parser.add_argument("--json-out", default=None, help="Optional explicit path to write JSON report.")
    parser.add_argument("--env", default=None, help="Optional explicit path to .env file.")
    parser.add_argument("--timeout", type=int, default=240, help="LLM request timeout seconds (default: 240).")
    parser.add_argument("--max-tokens", type=int, default=1536, help="Max tokens for explanation (default: 1536).")
    args = parser.parse_args()

    output_xml = Path(args.output_xml)
    if not output_xml.is_file():
        print(f"[explainer] ERROR: output.xml not found: {output_xml}", file=sys.stderr)
        return 1

    summary = extract_failures(output_xml)
    report_out = Path(args.report_out) if args.report_out else None
    json_out = Path(args.json_out) if args.json_out else None

    if summary["failed_tests"] == 0:
        msg = (
            f"All {summary['total_tests']} Robot Framework assurance tests PASSED "
            f"({output_xml.name}); no failures to explain."
        )
        print(msg)
        payload = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "status": "all_passed",
            "summary": summary,
            "explanation_markdown": msg,
        }
        write_reports(report_out, json_out, f"# Assurance Explanation\n\n{msg}\n", payload)
        return 0

    diff_text = ""
    if args.diff_file:
        dp = Path(args.diff_file)
        if dp.is_file():
            diff_text = dp.read_text(encoding="utf-8", errors="replace")

    intents_text = ""
    if args.intents_file:
        ip = Path(args.intents_file)
        if ip.is_file():
            intents_text = ip.read_text(encoding="utf-8", errors="replace")

    try:
        client = LLMClient(env_path=args.env, timeout=args.timeout)
    except LLMClientError as exc:
        print(f"[explainer] ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"=== LLM Failure Explainer ({summary['failed_tests']}/{summary['total_tests']} tests failed; "
        f"model={client.config.model}) ==="
    )

    user_prompt = build_explainer_prompt(summary, intents_text, diff_text)
    try:
        resp = client.chat(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=args.max_tokens,
            temperature=0.1,
            timeout=args.timeout,
        )
    except LLMClientError as exc:
        print(f"[explainer] ERROR calling local LLM: {exc}", file=sys.stderr)
        return 1

    explanation = client.redact(resp.content.strip())
    failed_list_md = "\n".join(
        f"- `{f['suite']}.{f['test']}`" for f in summary["failures"]
    )
    full_md = (
        f"# Robot Framework Failure Explanation\n\n"
        f"- **Model**: `{resp.model}` (advisory only — no changes applied)\n"
        f"- **Result**: `{summary['passed_tests']}/{summary['total_tests']}` passed, "
        f"`{summary['failed_tests']}` failed\n"
        f"- **LLM Elapsed**: `{resp.elapsed_seconds}s`\n\n"
        f"## Failed Tests Detected in `output.xml`\n\n"
        f"{failed_list_md}\n\n"
        f"{explanation}\n"
    )

    json_payload = client.redact_data(
        {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "status": "explained",
            "model": resp.model,
            "elapsed_seconds": resp.elapsed_seconds,
            "attempts": resp.attempts,
            "usage": resp.usage,
            "summary": summary,
            "explanation_markdown": explanation,
        }
    )

    write_reports(report_out, json_out, full_md, json_payload)

    print("")
    print(explanation)
    print("")
    if report_out is not None:
        print(f"[explainer] Saved explanation report to {report_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
