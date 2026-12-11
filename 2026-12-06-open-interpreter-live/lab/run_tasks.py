#!/usr/bin/env python3
"""Run Open Interpreter NetOps remediation tasks against local Ollama qwen3:8b.

Safety guardrails:
- Refuses to run with auto_run=True unless executing as the unprivileged sandbox
  user inside the designated sandbox directory.
- Times every individual LLM completion call and every task (wall-clock seconds).
- Caps LLM turns per task to prevent runaway loops on CPU-only local models.
- Records full structured transcript (prompts, code executed, outputs, replies,
  and per-call timings) to JSON and human-readable log files.
"""

from __future__ import annotations

import getpass
import json
import os
import pathlib
import sys
import time
import warnings
from typing import Any

# Suppress deprecation warning from open-interpreter's pkg_resources import
# (required with setuptools<81 on Python 3.12).
warnings.filterwarnings("ignore", message="pkg_resources is deprecated")

from interpreter import interpreter  # noqa: E402


MODEL_NAME = os.environ.get("OI_MODEL", "ollama_chat/qwen3:8b")
API_BASE = os.environ.get("OI_API_BASE", "http://127.0.0.1:11434")
EXPECTED_USER = os.environ.get("OI_SANDBOX_USER", "oi-sandbox")
SANDBOX_DIR = pathlib.Path(os.environ.get("OI_SANDBOX_DIR", os.getcwd())).resolve()
RESULTS_DIR = pathlib.Path(os.environ.get("OI_RESULTS_DIR", str(SANDBOX_DIR / "results"))).resolve()
MAX_LLM_CALLS_PER_TASK = int(os.environ.get("OI_MAX_CALLS", "3"))

SYSTEM_MESSAGE = (
    "/no_think\n"
    "You are Open Interpreter in an isolated local NetOps lab sandbox. "
    "All files are fictional RFC 5737 test fixtures. Work ONLY in the current directory. "
    "Write ONE short, clean ```python code block to complete and print the verified result, "
    "then reply with a brief 3-line summary based only on the printed output."
)

TASKS = [
    {
        "id": "task1_resolv",
        "title": "Fix lab resolver config (resolv.lab.conf)",
        "prompt": (
            "Write a short Python script using open() and ipaddress.ip_address() to fix resolv.lab.conf in place: "
            "1) fix typo 'namserver' to 'nameserver', "
            "2) remove duplicate 'nameserver' lines, "
            "3) drop any 'nameserver' line whose IP is invalid (do not substitute a new IP), "
            "4) keep comments, domain, search, and options lines intact. "
            "Print the final resolv.lab.conf."
        ),
    },
    {
        "id": "task2_routes",
        "title": "Summarize routing table (routes.json)",
        "prompt": (
            "Write a short Python script to read routes.json (JSON object with top-level key 'routes', a list of route dicts). "
            "Compute total routes, counts by 'interface', counts by 'protocol', min and max 'metric', "
            "and the max-metric route's destination, next_hop, interface, and protocol. "
            "Write the summary to routes_summary.txt and print it."
        ),
    },
    {
        "id": "task3_subnets",
        "title": "Find duplicate subnet allocation (subnets.json)",
        "prompt": (
            "Write a short Python script to read subnets.json (JSON object with top-level key 'allocations', a list of dicts with keys id, site, vlan, name, cidr). "
            "Find any duplicate 'cidr' values, write the duplicate CIDR and each conflicting allocation's id, site, vlan, and name "
            "to duplicate_subnets.txt, and print it."
        ),
    },
]


def enforce_sandbox_guard() -> None:
    """Abort unless running as the unprivileged sandbox user inside SANDBOX_DIR."""
    uid = os.geteuid()
    user = getpass.getuser()
    cwd = pathlib.Path.cwd().resolve()

    if uid == 0:
        raise SystemExit("REFUSED: will not enable auto_run as root (uid=0).")
    if user != EXPECTED_USER:
        raise SystemExit(
            f"REFUSED: expected sandbox user '{EXPECTED_USER}', got '{user}'. "
            "auto_run is permitted only as the unprivileged sandbox user."
        )
    try:
        cwd.relative_to(SANDBOX_DIR)
    except ValueError:
        raise SystemExit(
            f"REFUSED: cwd '{cwd}' is outside sandbox dir '{SANDBOX_DIR}'. "
            "auto_run is scoped strictly to the sandbox directory."
        )


def configure_interpreter() -> None:
    interpreter.offline = True
    interpreter.auto_run = True
    interpreter.loop = False
    interpreter.safe_mode = "off"
    interpreter.max_output = 2000
    interpreter.llm.model = MODEL_NAME
    interpreter.llm.api_base = API_BASE
    interpreter.llm.supports_functions = False
    interpreter.llm.supports_vision = False
    interpreter.llm.context_window = 8192
    interpreter.llm.max_tokens = 640
    interpreter.llm.temperature = 0
    interpreter.system_message = SYSTEM_MESSAGE


def run_all_tasks() -> dict[str, Any]:
    enforce_sandbox_guard()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_interpreter()

    orig_completions = interpreter.llm.completions
    current_task_calls: list[dict[str, Any]] = []

    def timed_completions(**kwargs: Any):
        call_index = len(current_task_calls) + 1
        if call_index > MAX_LLM_CALLS_PER_TASK:
            raise RuntimeError(
                f"Reached max LLM calls ({MAX_LLM_CALLS_PER_TASK}) for this task; stopping loop."
            )
        t0 = time.monotonic()
        chunks = 0
        kwargs.setdefault("think", False)
        try:
            for chunk in orig_completions(**kwargs):
                chunks += 1
                yield chunk
        finally:
            dt = round(time.monotonic() - t0, 2)
            current_task_calls.append(
                {
                    "call_index": call_index,
                    "wall_seconds": dt,
                    "stream_chunks": chunks,
                }
            )
            print(f"  [timing] LLM call #{call_index}: {dt:.2f}s ({chunks} chunks)", flush=True)

    interpreter.llm.completions = timed_completions

    run_started = time.monotonic()
    report: dict[str, Any] = {
        "model": MODEL_NAME,
        "api_base": API_BASE,
        "sandbox_user": getpass.getuser(),
        "sandbox_uid": os.geteuid(),
        "tasks": [],
    }

    for task in TASKS:
        print(f"\n=== {task['id']}: {task['title']} ===", flush=True)
        interpreter.messages = []
        current_task_calls = []
        t_task_start = time.monotonic()
        error_text = None
        messages: list[dict[str, Any]] = []
        try:
            messages = interpreter.chat(task["prompt"], display=False, stream=False) or []
        except Exception as exc:
            error_text = f"{type(exc).__name__}: {exc}"
            messages = list(getattr(interpreter, "messages", []) or [])
            print(f"  [error] {error_text}", flush=True)

        task_wall = round(time.monotonic() - t_task_start, 2)
        llm_wall = round(sum(c["wall_seconds"] for c in current_task_calls), 2)

        code_blocks = [
            {"format": m.get("format"), "content": m.get("content")}
            for m in messages
            if m.get("type") == "code"
        ]
        console_outputs = [
            {"format": m.get("format"), "content": m.get("content")}
            for m in messages
            if m.get("type") == "console"
        ]
        assistant_replies = [
            m.get("content")
            for m in messages
            if m.get("role") == "assistant" and m.get("type") == "message"
        ]

        task_record = {
            "id": task["id"],
            "title": task["title"],
            "prompt": task["prompt"],
            "wall_seconds": task_wall,
            "llm_wall_seconds": llm_wall,
            "llm_calls": current_task_calls,
            "code_blocks": code_blocks,
            "console_outputs": console_outputs,
            "assistant_replies": assistant_replies,
            "error": error_text,
            "raw_messages": messages,
        }
        report["tasks"].append(task_record)

        print(f"  [task done] wall={task_wall:.2f}s (llm={llm_wall:.2f}s across {len(current_task_calls)} calls)", flush=True)
        for idx, cb in enumerate(code_blocks, 1):
            print(f"  --- code block #{idx} ({cb.get('format')}) ---\n{cb.get('content')}", flush=True)
        for idx, out in enumerate(console_outputs, 1):
            print(f"  --- console output #{idx} ---\n{out.get('content')}", flush=True)
        for idx, rep in enumerate(assistant_replies, 1):
            print(f"  --- assistant reply #{idx} ---\n{rep}", flush=True)

    report["total_wall_seconds"] = round(time.monotonic() - run_started, 2)
    report["total_llm_calls"] = sum(len(t["llm_calls"]) for t in report["tasks"])
    report["total_llm_wall_seconds"] = round(sum(t["llm_wall_seconds"] for t in report["tasks"]), 2)

    out_json = RESULTS_DIR / "run_report.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n=== ALL TASKS COMPLETE: total_wall={report['total_wall_seconds']:.2f}s, "
          f"llm_calls={report['total_llm_calls']}, llm_wall={report['total_llm_wall_seconds']:.2f}s ===",
          flush=True)
    return report


if __name__ == "__main__":
    run_all_tasks()
