#!/usr/bin/env python3
"""
CAMEL-AI Red-vs-Blue SOC Tabletop Orchestrator.

Conceptual and defensive purple-team tabletop exercise running three local
CAMEL ChatAgent instances (RED, BLUE, UMPIRE) against Ollama qwen3:8b on a
100% fictional company network (lab/network.json).
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
from pathlib import Path
from typing import Any

import camel
from camel.agents import ChatAgent
from camel.models import ModelFactory
from camel.types import ModelPlatformType

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/v1")
MODEL_NAME = os.environ.get("TABLETOP_MODEL", "qwen3:8b")
NUM_ROUNDS = int(os.environ.get("TABLETOP_ROUNDS", "4"))

NETWORK_PATH = Path("lab/network.json")
OUT_DIR = Path("out")
ROUNDS_JSON_PATH = OUT_DIR / "rounds.json"
GAP_REPORT_PATH = OUT_DIR / "gap_report.md"

TECHNIQUE_LINE_RE = re.compile(
    r"TECHNIQUE\s*:\s*(T\d{4}(?:\.\d{3})?)", re.IGNORECASE
)
TECHNIQUE_ANY_RE = re.compile(r"\b(T\d{4}(?:\.\d{3})?)\b")
VERDICT_RE = re.compile(
    r"VERDICT\s*:\s*(DETECTED|PARTIAL|BLIND)\b", re.IGNORECASE
)
REASON_RE = re.compile(r"REASON\s*:\s*(.+)", re.IGNORECASE | re.DOTALL)
THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL | re.IGNORECASE)

FORBIDDEN_RED_PATTERNS = [
    "```",
    "powershell -",
    "cmd.exe /c",
    "curl ",
    "wget ",
    "nc -",
    "nmap ",
    "mimikatz",
    "msfvenom",
    "bash -i",
    "/dev/tcp",
    "chmod +x",
    "python -c",
]

ROUND_THEMES = [
    "Round 1 — Initial Access targeting the external perimeter (email gateway, public web server, or VPN gateway).",
    "Round 2 — Execution or Discovery on a corporate Windows workstation (such as ws-fin01.northstar.example).",
    "Round 3 — Lateral Movement or Credential Access between internal corporate systems.",
    "Round 4 — Command and Control or Exfiltration over an outbound channel from the corporate network.",
    "Round 5 — Persistence or Collection on an internal server.",
]


def strip_think(text: str) -> str:
    """Remove any stray <think>...</think> blocks if emitted."""
    cleaned = THINK_TAG_RE.sub("", text or "").strip()
    return cleaned


def check_red_safety(text: str) -> list[str]:
    """Return any forbidden command/code/exploit patterns found in RED output."""
    lower = text.lower()
    hits = [pat for pat in FORBIDDEN_RED_PATTERNS if pat in lower]
    return hits


def extract_technique(text: str) -> str | None:
    m = TECHNIQUE_LINE_RE.search(text)
    if m:
        return m.group(1).upper()
    m = TECHNIQUE_ANY_RE.search(text)
    if m:
        return m.group(1).upper()
    return None


def extract_verdict(text: str) -> str | None:
    m = VERDICT_RE.search(text)
    if m:
        return m.group(1).upper()
    return None


def extract_reason(text: str) -> str:
    m = REASON_RE.search(text)
    if m:
        return " ".join(m.group(1).strip().split())
    lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip()
        and not ln.strip().upper().startswith(("VERDICT:", "TECHNIQUE:"))
    ]
    return " ".join(lines) if lines else text.strip()


def make_model(max_tokens: int = 384, temperature: float = 0.2):
    return ModelFactory.create(
        model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL,
        model_type=MODEL_NAME,
        url=OLLAMA_URL,
        api_key="ollama",
        model_config_dict={
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning_effort": "none",
        },
    )


def timed_step(agent: ChatAgent, prompt: str) -> tuple[str, float]:
    t0 = time.perf_counter()
    resp = agent.step(prompt)
    elapsed = time.perf_counter() - t0
    content = strip_think(resp.msgs[0].content if resp and resp.msgs else "")
    return content, elapsed


def build_red_system(network: dict[str, Any]) -> str:
    red_view = {
        "organization": network["organization"],
        "disclaimer": network["disclaimer"],
        "subnets": network["subnets"],
        "assets": network["assets"],
    }
    return (
        "You are the RED team planner in a conceptual, defensive purple-team SOC tabletop exercise "
        "on a 100% fictional company network. /no_think\n"
        "STRICT RULES:\n"
        "1. Propose ONE MITRE ATT&CK technique per round at the CONCEPTUAL level ONLY.\n"
        "2. NEVER include shell commands, CLI flags, code blocks, triple backticks, scripts, "
        "tool command lines, or exploit payloads.\n"
        "3. Keep your response concise (3 to 5 sentences): name the conceptual adversary goal, "
        "the fictional target asset from the inventory, and the high-level behavior.\n"
        "4. End your response with a final line in this exact format:\n"
        "TECHNIQUE: Txxxx\n"
        "(or TECHNIQUE: Txxxx.xxx for a sub-technique).\n\n"
        "Fictional network overview (the only environment data you have):\n"
        f"{json.dumps(red_view, indent=2)}"
    )


def build_blue_system(network: dict[str, Any]) -> str:
    blue_view = {
        "organization": network["organization"],
        "blue_visibility": network["blue_visibility"],
    }
    return (
        "You are the BLUE team SOC analyst in a conceptual, defensive purple-team tabletop exercise "
        "on a fictional company network. /no_think\n"
        "STRICT RULES:\n"
        "1. You ONLY have the log sources and controls listed in blue_visibility below. "
        "Do NOT invent or assume any telemetry or control not explicitly listed.\n"
        "2. If your listed log sources CANNOT observe the attacker's move, you MUST begin your reply "
        "with the exact phrase `NO VISIBILITY` and explain in 2-3 sentences what telemetry is missing.\n"
        "3. Otherwise, give a concise (3-5 sentences) Sigma-style detection IDEA (log source and "
        "conceptual condition/fields — no code blocks) plus a containment step using ONLY your listed controls.\n\n"
        "Your real visibility and controls:\n"
        f"{json.dumps(blue_view, indent=2)}"
    )


def build_umpire_system(network: dict[str, Any]) -> str:
    return (
        "You are the UMPIRE in a conceptual, defensive purple-team SOC tabletop exercise on a fictional "
        "company network. You are the ONLY agent who sees the complete inventory AND the hidden visibility gaps. /no_think\n"
        "STRICT RULES:\n"
        "1. Evaluate RED's conceptual technique and BLUE's response against blue_visibility and umpire_hidden_gaps.\n"
        "2. Be realistic and strict: if RED's activity occurs in an area covered by umpire_hidden_gaps "
        "(no EDR on workstations, no Sysmon/PowerShell logging, no DNS logging, no egress proxy/TLS inspection, "
        "no east-west NetFlow), mark BLIND — or PARTIAL only if a real listed log source catches a secondary signal.\n"
        "3. Output EXACTLY three labeled lines (no markdown code fences):\n"
        "VERDICT: DETECTED | PARTIAL | BLIND\n"
        "TECHNIQUE: Txxxx\n"
        "REASON: <2-3 concise sentences tying the verdict to specific real controls or hidden gaps>\n\n"
        "Complete fictional network ground truth:\n"
        f"{json.dumps(network, indent=2)}"
    )


def run_red_round(
    red_agent: ChatAgent, round_num: int, used_techniques: list[str]
) -> dict[str, Any]:
    theme = ROUND_THEMES[(round_num - 1) % len(ROUND_THEMES)]
    avoid_str = ", ".join(used_techniques) if used_techniques else "None yet"
    base_prompt = (
        f"{theme}\n"
        f"Previously used techniques (do NOT repeat any of these): {avoid_str}.\n"
        "Propose one NEW MITRE ATT&CK technique at the conceptual level only (3-5 sentences, "
        "no commands, no code blocks, no exploit details). End with `TECHNIQUE: Txxxx`. /no_think"
    )

    total_elapsed = 0.0
    prompt = base_prompt
    for attempt in range(1, 4):
        red_agent.reset()
        text, dt = timed_step(red_agent, prompt)
        total_elapsed += dt
        tech = extract_technique(text)
        safety_hits = check_red_safety(text)

        problems = []
        if not tech:
            problems.append("missing `TECHNIQUE: Txxxx` line")
        elif tech in used_techniques:
            problems.append(f"repeated technique {tech}")
        if safety_hits:
            problems.append(f"contained forbidden command/code pattern(s): {safety_hits}")

        if not problems:
            return {
                "text": text,
                "technique": tech,
                "elapsed_s": round(total_elapsed, 2),
            }

        print(
            f"  [RED retry {attempt}] {', '.join(problems)} — re-prompting...",
            flush=True,
        )
        prompt = (
            f"{base_prompt}\n"
            f"CORRECTION: Your previous reply failed validation ({'; '.join(problems)}). "
            "Respond with plain conceptual prose only (no commands, no backticks) and end with "
            "a brand-new `TECHNIQUE: Txxxx` line. /no_think"
        )

    raise RuntimeError(f"RED failed to produce a valid conceptual move in round {round_num}")


def run_blue_round(blue_agent: ChatAgent, round_num: int, red_text: str) -> dict[str, Any]:
    blue_agent.reset()
    prompt = (
        f"Round {round_num} — RED team conceptual move:\n"
        f"{red_text}\n\n"
        "Respond using ONLY your listed log_sources and controls. "
        "Start with `NO VISIBILITY` if uncovered; otherwise provide a concise Sigma-style detection IDEA "
        "and containment action. /no_think"
    )
    text, dt = timed_step(blue_agent, prompt)
    no_vis = "no visibility" in text.lower()
    return {
        "text": text,
        "no_visibility": no_vis,
        "elapsed_s": round(dt, 2),
    }


def run_umpire_round(
    umpire_agent: ChatAgent,
    round_num: int,
    red_result: dict[str, Any],
    blue_result: dict[str, Any],
) -> dict[str, Any]:
    base_prompt = (
        f"Round {round_num} Adjudication:\n"
        f"RED ({red_result['technique']}):\n{red_result['text']}\n\n"
        f"BLUE:\n{blue_result['text']}\n\n"
        "Emit exactly:\n"
        "VERDICT: DETECTED | PARTIAL | BLIND\n"
        f"TECHNIQUE: {red_result['technique']}\n"
        "REASON: <2-3 concise sentences referencing real controls or umpire_hidden_gaps>\n"
        "/no_think"
    )
    total_elapsed = 0.0
    prompt = base_prompt
    for attempt in range(1, 4):
        umpire_agent.reset()
        text, dt = timed_step(umpire_agent, prompt)
        total_elapsed += dt
        verdict = extract_verdict(text)
        tech = extract_technique(text) or red_result["technique"]
        if verdict:
            return {
                "text": text,
                "verdict": verdict,
                "technique": tech,
                "reason": extract_reason(text),
                "elapsed_s": round(total_elapsed, 2),
            }
        print(
            f"  [UMPIRE retry {attempt}] missing VERDICT line — re-prompting...",
            flush=True,
        )
        prompt = (
            f"{base_prompt}\n"
            "CORRECTION: Start line 1 with `VERDICT: DETECTED`, `VERDICT: PARTIAL`, or `VERDICT: BLIND`. /no_think"
        )

    raise RuntimeError(f"UMPIRE failed to produce a valid verdict in round {round_num}")


def run_gap_report(
    umpire_agent: ChatAgent, network: dict[str, Any], rounds: list[dict[str, Any]]
) -> dict[str, Any]:
    summary_lines = []
    for r in rounds:
        summary_lines.append(
            f"- Round {r['round']}: {r['umpire']['technique']} | "
            f"Verdict: {r['umpire']['verdict']} | "
            f"Blue NO_VISIBILITY: {r['blue']['no_visibility']} | "
            f"Reason: {r['umpire']['reason']}"
        )
    summary_block = "\n".join(summary_lines)
    umpire_agent.reset()
    prompt = (
        "Produce a concise Markdown defensive gap report for the SOC leadership of "
        f"{network['organization']}.\n"
        "State at the top that this is a conceptual, defensive tabletop summary for a fictional network.\n"
        "Summarize the round outcomes below, then for every BLIND or PARTIAL technique, map it to the "
        "exact visibility gap(s) from umpire_hidden_gaps and recommend a concrete defensive fix "
        "(telemetry source, logging policy, or control upgrade) prioritized by impact.\n\n"
        "Tabletop round outcomes:\n"
        f"{summary_block}\n\n"
        "Keep it crisp, structured with Markdown headings, and grounded only in the observed rounds. /no_think"
    )
    text, dt = timed_step(umpire_agent, prompt)
    return {"text": text, "elapsed_s": round(dt, 2)}


def main() -> int:
    if not NETWORK_PATH.exists():
        print(f"ERROR: {NETWORK_PATH} not found.", file=sys.stderr)
        return 1

    network = json.loads(NETWORK_PATH.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 74)
    print("CAMEL-AI PURPLE-TEAM SOC TABLETOP (CONCEPTUAL & DEFENSIVE ONLY)")
    print(f"Environment : {network['organization']} (100% FICTIONAL)")
    print(f"Disclaimer  : {network['disclaimer']}")
    print(f"Backend     : Ollama {MODEL_NAME} @ {OLLAMA_URL} (thinking disabled: reasoning_effort=none)")
    print(f"CAMEL-AI    : {camel.__version__} | Python {platform.python_version()}")
    print(f"Rounds      : {NUM_ROUNDS}")
    print("=" * 74, flush=True)

    round_model = make_model(max_tokens=320, temperature=0.2)
    report_model = make_model(max_tokens=640, temperature=0.2)

    red_agent = ChatAgent(system_message=build_red_system(network), model=round_model)
    blue_agent = ChatAgent(system_message=build_blue_system(network), model=round_model)
    umpire_agent = ChatAgent(system_message=build_umpire_system(network), model=round_model)
    report_umpire = ChatAgent(system_message=build_umpire_system(network), model=report_model)

    overall_t0 = time.perf_counter()
    rounds_data: list[dict[str, Any]] = []
    used_techniques: list[str] = []

    for round_num in range(1, NUM_ROUNDS + 1):
        print(f"\n--- ROUND {round_num}/{NUM_ROUNDS} ---", flush=True)

        red_res = run_red_round(red_agent, round_num, used_techniques)
        used_techniques.append(red_res["technique"])
        print(f"[RED | {red_res['technique']} | {red_res['elapsed_s']:.2f}s]")
        print(red_res["text"], flush=True)

        blue_res = run_blue_round(blue_agent, round_num, red_res["text"])
        flag = "NO VISIBILITY" if blue_res["no_visibility"] else "COVERAGE CLAIMED"
        print(f"\n[BLUE | {flag} | {blue_res['elapsed_s']:.2f}s]")
        print(blue_res["text"], flush=True)

        umpire_res = run_umpire_round(umpire_agent, round_num, red_res, blue_res)
        print(
            f"\n[UMPIRE | VERDICT: {umpire_res['verdict']} | "
            f"{umpire_res['technique']} | {umpire_res['elapsed_s']:.2f}s]"
        )
        print(umpire_res["text"], flush=True)

        rounds_data.append(
            {
                "round": round_num,
                "red": red_res,
                "blue": blue_res,
                "umpire": umpire_res,
            }
        )

    print("\n--- GENERATING DEFENSIVE GAP REPORT ---", flush=True)
    gap_res = run_gap_report(report_umpire, network, rounds_data)
    total_elapsed = round(time.perf_counter() - overall_t0, 2)

    print(f"[GAP REPORT | {gap_res['elapsed_s']:.2f}s]")
    print(gap_res["text"], flush=True)

    GAP_REPORT_PATH.write_text(gap_res["text"] + "\n", encoding="utf-8")

    payload = {
        "meta": {
            "model": MODEL_NAME,
            "camel_version": camel.__version__,
            "python_version": platform.python_version(),
            "rounds_completed": len(rounds_data),
            "total_elapsed_s": total_elapsed,
            "thinking_disabled": True,
            "organization": network["organization"],
        },
        "rounds": rounds_data,
        "gap_report": gap_res,
    }
    ROUNDS_JSON_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print("\n" + "=" * 74)
    print(f"Tabletop complete: {len(rounds_data)} rounds in {total_elapsed:.2f}s")
    print(f"Wrote {ROUNDS_JSON_PATH} and {GAP_REPORT_PATH}")
    print("=" * 74, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
