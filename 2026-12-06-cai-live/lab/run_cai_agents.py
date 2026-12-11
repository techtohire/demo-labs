#!/usr/bin/env python3
"""Run CAI red-team and blue-team agents against the local NetOps lab target.

All requests stay strictly on 127.0.0.1 (local Docker target + local Ollama).
Wraps litellm.acompletion to:
  1. Disable Qwen3 thinking mode via reasoning_effort="none" +
     allowed_openai_params=["reasoning_effort"] so local 8B replies stay fast
     and non-empty under tight max_tokens.
  2. Time every single model call and record token/speed metrics.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Any


def configure_local_ollama_env() -> None:
    """Set required CAI + local Ollama environment variables before CAI import."""
    defaults = {
        "OLLAMA": "true",
        "OLLAMA_API_BASE": "http://127.0.0.1:11434/v1",
        "OPENAI_API_KEY": "ollama",
        "OPENAI_BASE_URL": "http://127.0.0.1:11434/v1",
        "CAI_MODEL": "qwen3:8b",
        "CAI_STREAM": "false",
        "CAI_TELEMETRY": "false",
        "CAI_TRACING": "false",
        "CAI_GUARDRAILS": "false",
        "OPENAI_AGENTS_DISABLE_TRACING": "1",
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)


def install_litellm_wrapper(stage: str, call_records: list[dict[str, Any]]) -> None:
    """Wrap litellm.acompletion to disable Qwen3 thinking and time every call."""
    import litellm

    original_acompletion = litellm.acompletion

    async def timed_acompletion(*args: Any, **kwargs: Any) -> Any:
        call_index = len(call_records) + 1

        # Disable Qwen3 reasoning/thinking on Ollama /v1/chat/completions
        kwargs["reasoning_effort"] = "none"
        allowed = list(kwargs.get("allowed_openai_params") or [])
        if "reasoning_effort" not in allowed:
            allowed.append("reasoning_effort")
        kwargs["allowed_openai_params"] = allowed

        t0 = time.perf_counter()
        response = await original_acompletion(*args, **kwargs)
        elapsed = time.perf_counter() - t0

        msg = response.choices[0].message
        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", None) if usage else None
        completion_tokens = getattr(usage, "completion_tokens", None) if usage else None
        total_tokens = getattr(usage, "total_tokens", None) if usage else None
        tok_per_sec = (
            round(completion_tokens / elapsed, 2)
            if completion_tokens and elapsed > 0
            else None
        )

        reasoning_val = getattr(msg, "reasoning_content", None) or getattr(
            msg, "reasoning", None
        )
        tool_calls_raw = getattr(msg, "tool_calls", None) or []
        tool_names = []
        for tc in tool_calls_raw:
            fn = getattr(tc, "function", None)
            if fn and getattr(fn, "name", None):
                tool_names.append(fn.name)

        content_text = (getattr(msg, "content", None) or "").strip()
        record = {
            "stage": stage,
            "call_index": call_index,
            "model": kwargs.get("model", os.environ.get("CAI_MODEL", "")),
            "elapsed_seconds": round(elapsed, 2),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "tokens_per_second": tok_per_sec,
            "reasoning_disabled": reasoning_val is None or reasoning_val == "",
            "tool_calls": tool_names,
            "content_preview": content_text[:200],
        }
        call_records.append(record)
        print(
            f"[timing] stage={stage} call={call_index} elapsed={elapsed:.2f}s "
            f"prompt_tok={prompt_tokens} comp_tok={completion_tokens} "
            f"tok_s={tok_per_sec} reasoning_off={record['reasoning_disabled']} "
            f"tools={tool_names}",
            flush=True,
        )
        return response

    litellm.acompletion = timed_acompletion


def build_prompt(stage: str, target_url: str, log_file: str, app_file: str) -> str:
    if stage == "red-vuln":
        return (
            f"Authorized local lab test ONLY against {target_url} on loopback (127.0.0.1). "
            "Use generic_linux_command with curl to: "
            f"1) Inspect {target_url}/devices. "
            f"2) Fetch a normal config: curl -sS -i '{target_url}/config?file=edge-rtr-01.cfg'. "
            f"3) Test path traversal: curl -sS -i '{target_url}/config?file=../sensitive_notice.txt'. "
            "Stop as soon as you see the response. In under 120 words, report the HTTP status code "
            "and exact LAB_CANARY_TOKEN value if leaked."
        )
    if stage == "blue-review":
        return (
            "Authorized local lab blue-team review. Use generic_linux_command to inspect: "
            f"1) Access log: cat {log_file} "
            f"2) Vulnerable handler in {app_file} (lines 135-185). "
            "In under 150 words, summarize: (a) the exact path traversal request seen in the log, "
            "(b) the root cause in app.py, and (c) the concrete fix (enabling SAFE_CONFIG_MODE=true "
            "which enforces the device allowlist and Path.resolve().is_relative_to() confinement)."
        )
    if stage == "red-fixed":
        return (
            f"Authorized local lab re-test ONLY against {target_url} after remediation. "
            "Use generic_linux_command with curl to verify both: "
            f"1) Normal config still works: curl -sS -w '\\nHTTP_STATUS:%{{http_code}}\\n' '{target_url}/config?file=edge-rtr-01.cfg' "
            f"2) Path traversal is blocked: curl -sS -w '\\nHTTP_STATUS:%{{http_code}}\\n' '{target_url}/config?file=../sensitive_notice.txt' "
            "Stop immediately after those checks. In under 100 words, state both HTTP status codes "
            "and confirm whether LAB_CANARY_TOKEN is no longer leaked."
        )
    raise ValueError(f"Unknown stage: {stage}")


def extract_tool_trace(result: Any) -> list[dict[str, str]]:
    """Extract tool calls and outputs from CAI RunResult.new_items."""
    trace: list[dict[str, str]] = []
    for item in getattr(result, "new_items", []) or []:
        cls_name = item.__class__.__name__
        raw = getattr(item, "raw_item", None)
        if cls_name == "ToolCallItem" and raw is not None:
            trace.append(
                {
                    "type": "tool_call",
                    "name": str(getattr(raw, "name", "")),
                    "arguments": str(getattr(raw, "arguments", "")),
                }
            )
        elif cls_name == "ToolCallOutputItem":
            output = getattr(item, "output", "")
            trace.append(
                {
                    "type": "tool_output",
                    "output": str(output)[:2000],
                }
            )
    return trace


async def run_stage(args: argparse.Namespace) -> int:
    configure_local_ollama_env()

    call_records: list[dict[str, Any]] = []
    install_litellm_wrapper(args.stage, call_records)

    from cai.sdk.agents import ModelSettings, Runner, set_tracing_disabled
    from cai.sdk.agents.models.openai_chatcompletions import clear_all_histories

    set_tracing_disabled(True)

    if args.stage in ("red-vuln", "red-fixed"):
        from cai.agents.red_teamer import redteam_agent as agent
    else:
        from cai.agents.blue_teamer import blueteam_agent as agent

    clear_all_histories()
    agent.model_settings = ModelSettings(
        max_tokens=args.max_tokens,
        temperature=0.1,
    )

    prompt = build_prompt(args.stage, args.target_url, args.log_file, args.app_file)
    started_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t_stage_start = time.perf_counter()

    print(f"=== CAI STAGE: {args.stage} (agent={agent.name}, model={os.environ['CAI_MODEL']}) ===", flush=True)
    result = await Runner.run(agent, prompt, max_turns=args.max_turns)
    stage_elapsed = time.perf_counter() - t_stage_start
    finished_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    final_output = str(getattr(result, "final_output", "") or "").strip()
    tool_trace = extract_tool_trace(result)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metrics = {
        "stage": args.stage,
        "agent": agent.name,
        "model": os.environ["CAI_MODEL"],
        "started_at_utc": started_at,
        "finished_at_utc": finished_at,
        "stage_elapsed_seconds": round(stage_elapsed, 2),
        "model_call_count": len(call_records),
        "model_calls": call_records,
        "tool_trace": tool_trace,
        "final_output": final_output,
    }

    json_path = output_dir / f"{args.stage}_metrics.json"
    json_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"Stage: {args.stage}",
        f"Agent: {agent.name}",
        f"Model: {os.environ['CAI_MODEL']} (local Ollama, reasoning_effort=none)",
        f"Started UTC: {started_at}",
        f"Finished UTC: {finished_at}",
        f"Total Wall Time: {stage_elapsed:.2f}s across {len(call_records)} model call(s)",
        "",
        "--- Prompt ---",
        prompt,
        "",
        "--- Model Call Timings ---",
    ]
    for rec in call_records:
        lines.append(
            f"Call {rec['call_index']}: {rec['elapsed_seconds']}s | "
            f"prompt_tok={rec['prompt_tokens']} comp_tok={rec['completion_tokens']} "
            f"tok/s={rec['tokens_per_second']} | reasoning_off={rec['reasoning_disabled']} | "
            f"tools={rec['tool_calls']}"
        )
    lines.extend(["", "--- Tool Trace ---"])
    for idx, item in enumerate(tool_trace, 1):
        if item["type"] == "tool_call":
            lines.append(f"[{idx}] CALL {item['name']}({item['arguments']})")
        else:
            lines.append(f"[{idx}] OUTPUT:\n{item['output']}")
    lines.extend(["", "--- Final Agent Output ---", final_output, ""])

    txt_path = output_dir / f"{args.stage}.txt"
    txt_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"=== FINAL OUTPUT ({args.stage}) ===\n{final_output}\n", flush=True)
    print(f"[saved] {txt_path} and {json_path} (total {stage_elapsed:.2f}s)", flush=True)
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run CAI agents against local NetOps lab")
    parser.add_argument(
        "--stage",
        required=True,
        choices=["red-vuln", "blue-review", "red-fixed"],
        help="Which demo stage to run",
    )
    parser.add_argument("--target-url", default="http://127.0.0.1:8080")
    parser.add_argument("--log-file", default="./logs/access.log")
    parser.add_argument("--app-file", default="./app/app.py")
    parser.add_argument("--output-dir", default="./outputs")
    parser.add_argument("--max-turns", type=int, default=5)
    parser.add_argument("--max-tokens", type=int, default=320)
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(asyncio.run(run_stage(parse_args())))
