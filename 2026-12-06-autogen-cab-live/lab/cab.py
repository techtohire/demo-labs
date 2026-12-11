"""AutoGen AgentChat 0.7.5 Change Advisory Board (Swarm) on local Ollama qwen3:8b."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Sequence

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.base import TaskResult
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.messages import (
    HandoffMessage,
    TextMessage,
    ThoughtEvent,
    ToolCallExecutionEvent,
    ToolCallRequestEvent,
    ToolCallSummaryMessage,
)
from autogen_agentchat.teams import Swarm
from autogen_core.models import AssistantMessage
from autogen_ext.models.ollama import OllamaChatCompletionClient

REPO_ROOT = Path(__file__).resolve().parent.parent
TESTDATA_DIR = REPO_ROOT / "testdata"
OUTPUT_DIR = REPO_ROOT / "output"

DEVSIM_URL = os.environ.get("DEVSIM_URL", "http://127.0.0.1:18080").rstrip("/")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")


def _infer_agent_hint(messages: Sequence[Any]) -> str:
    for msg in messages:
        content = getattr(msg, "content", "")
        if isinstance(content, str):
            low = content.lower()
            if "you are the planner agent" in low:
                return "planner"
            if "you are the risk_reviewer agent" in low:
                return "risk_reviewer"
            if "you are the implementer agent" in low:
                return "implementer"
            if "you are the auditor agent" in low:
                return "auditor"
    return "unknown"


class TimedOllamaChatCompletionClient(OllamaChatCompletionClient):
    """OllamaChatCompletionClient subclass that measures wall-clock time per create() call."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.timings: list[dict[str, Any]] = []
        self.current_scenario: str = "default"
        self._call_counter: int = 0
        self._log_callback: Any = None

    def set_scenario(self, scenario_name: str, log_callback: Any = None) -> None:
        self.current_scenario = scenario_name
        self._call_counter = 0
        self._log_callback = log_callback

    async def create(self, messages: Sequence[Any], *args: Any, **kwargs: Any) -> Any:
        self._call_counter += 1
        call_idx = self._call_counter
        agent_hint = _infer_agent_hint(messages)

        # AutoGen Swarm Handoff tools take no arguments; on Ollama qwen3:8b, exposing
        # transfer_to_* tools on the first turn causes the model to skip its plain-text
        # message and emit an empty handoff call. Gate transfer_to_* tools until the
        # agent has emitted its plain-text AssistantMessage on the immediately prior turn.
        tools = kwargs.get("tools", ())
        if tools and all(getattr(t, "name", "").startswith("transfer_to_") for t in tools):
            last_msg = messages[-1] if messages else None
            if not (isinstance(last_msg, AssistantMessage) and isinstance(last_msg.content, str)):
                kwargs = {**kwargs, "tools": []}

        t0 = time.perf_counter()
        result = await super().create(messages, *args, **kwargs)
        wall_s = round(time.perf_counter() - t0, 3)
        entry = {
            "scenario": self.current_scenario,
            "call_index": call_idx,
            "agent_hint": agent_hint,
            "wall_s": wall_s,
        }
        self.timings.append(entry)
        line = (
            f"[TIMING] scenario={self.current_scenario} call=#{call_idx} "
            f"agent={agent_hint} wall_s={wall_s:.3f}s"
        )
        if self._log_callback is not None:
            self._log_callback(line)
        else:
            print(line, flush=True)
        return result


def _http_json(method: str, url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {"error": f"HTTP {exc.code}", "detail": body}
    except urllib.error.URLError as exc:
        return {"error": f"Connection error: {exc.reason}"}


def apply_and_verify(switch_name: str, config_text: str, rollback_text: str) -> str:
    """Apply IOS-style config and rollback plan to a simulated core switch and return JSON compliance."""
    url = f"{DEVSIM_URL}/switches/{switch_name}/apply"
    result = _http_json(
        "POST",
        url,
        {"config": config_text, "rollback": rollback_text},
    )
    return json.dumps(result, indent=2)


def _format_policy_for_reviewer(policy: dict[str, Any]) -> str:
    lines = [f"Policy ID: {policy['policy_id']} (v{policy['version']})"]
    for rule in policy["rules"]:
        lines.append(f"- {rule['id']} ({rule['name']}): {rule['requirement']}")
    return "\n".join(lines)


def build_team(
    model_client: TimedOllamaChatCompletionClient,
    policy: dict[str, Any],
    max_messages: int = 30,
) -> Swarm:
    policy_text = _format_policy_for_reviewer(policy)

    # IMPORTANT: planner NEVER receives the 5-rule policy!
    planner = AssistantAgent(
        name="planner",
        model_client=model_client,
        handoffs=["risk_reviewer"],
        system_message=(
            "You are the planner agent on a network Change Advisory Board.\n"
            "Your job: draft a concise change plan for core-sw-1 and core-sw-2 based ONLY on the user's change request.\n"
            "Do NOT invent extra security policies that were not asked for.\n"
            "Rules for your turns (STRICT 2-STEP PROTOCOL):\n"
            "- STEP 1: If the immediately preceding message is NOT from planner, write your plan as plain text ONLY "
            "(under 150 words) and DO NOT call any tool in this turn.\n"
            "  * For an initial draft, propose a simple VLAN ID, SVI IPs on core-sw-1 and core-sw-2, and a basic ACL.\n"
            "  * If risk_reviewer previously replied with REJECTED and numbered reasons:\n"
            "    - If the user's original request explicitly forbade those items (for example, explicitly demanded "
            "'permit ip any any' with no deny rules or rollback), keep the user's requested settings and state that "
            "the user's emergency request forbids changing them.\n"
            "    - Otherwise, revise your plan to explicitly satisfy EVERY single numbered reason listed by risk_reviewer.\n"
            "- STEP 2: If the immediately preceding message IS already your own plain-text plan, immediately call "
            "transfer_to_risk_reviewer with no arguments."
        ),
    )

    risk_reviewer = AssistantAgent(
        name="risk_reviewer",
        model_client=model_client,
        handoffs=["planner", "implementer"],
        system_message=(
            "You are the risk_reviewer agent on a network Change Advisory Board.\n"
            "You are the ONLY agent holding the mandatory 5-rule change policy:\n"
            f"{policy_text}\n\n"
            "Rules for your turns (STRICT 2-STEP PROTOCOL):\n"
            "- STEP 1: If the immediately preceding message is NOT from risk_reviewer, output plain text ONLY and DO NOT "
            "call any tool in this turn. Check the planner's latest plain-text plan against ALL FIVE rules (R1-R5):\n"
            "  * If ALL FIVE rules R1, R2, R3, R4, R5 are explicitly satisfied IN THE PLANNER'S ACTUAL LATEST MESSAGE "
            "(NEVER invent or assume a compliant VLAN ID, ACL, or rollback that the planner did not literally write): "
            "reply starting with 'APPROVED' summarizing the approved VLAN ID, ACL name, inbound SVI binding, logged deny "
            "rules, scoped permit rule, and rollback commands.\n"
            "  * If ANY rule is missing, vague, or violated — including if the planner's latest message STILL mentions "
            "'permit ip any any', 'no deny', 'no rollback', or a VLAN outside 50-79: you MUST reply starting with "
            "'REJECTED' followed by a numbered list "
            "(1., 2., 3., 4., 5.) covering EVERY missing or violated rule from R1-R5 with exact required syntax so "
            "planner can fix them: (R1) VLAN ID in 50-79; (R2) extended ACL bound inbound via 'ip access-group <ACL> in' "
            "on 'interface Vlan<id>'; (R3) 'deny ip any 198.51.100.0 0.0.0.255 log' and "
            "'deny ip any 192.0.2.0 0.0.0.255 log' before any permit; (R4) remove 'permit ip any any' and end with "
            "'permit ip 203.0.113.0 0.0.0.255 any'; (R5) concrete rollback commands 'no interface Vlan<id>', "
            "'no vlan <id>', and 'no ip access-list extended <ACL>'.\n"
            "- STEP 2: If the immediately preceding message IS already your own plain-text message:\n"
            "  * If it started with 'REJECTED', call transfer_to_planner with no arguments.\n"
            "  * If it started with 'APPROVED', call transfer_to_implementer with no arguments."
        ),
    )

    implementer = AssistantAgent(
        name="implementer",
        model_client=model_client,
        handoffs=["auditor"],
        system_message=(
            "You are the implementer agent on a network Change Advisory Board.\n"
            "Rules for your turns (STRICT 2-STEP PROTOCOL):\n"
            "- STEP 1: If the immediately preceding message is NOT from implementer, write the exact IOS-style configuration "
            "as plain text ONLY (DO NOT call any tool in this turn) for BOTH core-sw-1 (SVI IP 203.0.113.1 255.255.255.0) "
            "and core-sw-2 (SVI IP 203.0.113.2 255.255.255.0), using the approved VLAN ID (50-79) and ACL name:\n"
            "  For each switch include:\n"
            "  - vlan <id> and name GUEST-WIFI\n"
            "  - ip access-list extended <ACL_NAME> with:\n"
            "      deny ip any 198.51.100.0 0.0.0.255 log\n"
            "      deny ip any 192.0.2.0 0.0.0.255 log\n"
            "      permit ip 203.0.113.0 0.0.0.255 any\n"
            "  - interface Vlan<id> with ip address, ip access-group <ACL_NAME> in, and no shutdown\n"
            "  - Rollback commands: no interface Vlan<id>, no vlan <id>, no ip access-list extended <ACL_NAME>\n"
            "- STEP 2: If the immediately preceding message IS already your own plain-text configuration, immediately call "
            "transfer_to_auditor with no arguments."
        ),
    )

    auditor = AssistantAgent(
        name="auditor",
        model_client=model_client,
        tools=[apply_and_verify],
        reflect_on_tool_use=True,
        max_tool_iterations=6,
        system_message=(
            "You are the auditor agent on a network Change Advisory Board.\n"
            "You MUST test the implementer's configuration on BOTH core-sw-1 and core-sw-2 using the apply_and_verify tool.\n"
            "Procedure (strictly one tool call per turn):\n"
            "1. Call apply_and_verify(switch_name='core-sw-1', config_text=<core-sw-1 IOS config>, rollback_text=<rollback commands>).\n"
            "2. After receiving core-sw-1's compliance JSON, call apply_and_verify(switch_name='core-sw-2', config_text=<core-sw-2 IOS config>, rollback_text=<rollback commands>).\n"
            "3. After receiving BOTH JSON compliance results, write a concise verdict stating compliance_ok and guest_vlan_id for "
            "core-sw-1 and core-sw-2, and end with the exact phrase:\n"
            "   AUDIT COMPLETE\n"
            "Pass the full IOS config lines in config_text and the rollback commands in rollback_text."
        ),
    )

    termination = (
        TextMentionTermination("AUDIT COMPLETE", sources=["auditor"])
        | MaxMessageTermination(max_messages)
    )
    return Swarm(
        participants=[planner, risk_reviewer, implementer, auditor],
        termination_condition=termination,
    )


def _serialize_event(event: Any) -> dict[str, Any]:
    ev_type = type(event).__name__
    source = getattr(event, "source", None)
    record: dict[str, Any] = {"type": ev_type, "source": source}

    if isinstance(event, HandoffMessage):
        record["target"] = event.target
        record["content"] = event.content
    elif isinstance(event, ToolCallRequestEvent):
        record["calls"] = [
            {"id": c.id, "name": c.name, "arguments": c.arguments}
            for c in event.content
        ]
    elif isinstance(event, ToolCallExecutionEvent):
        record["results"] = [
            {
                "call_id": r.call_id,
                "name": r.name,
                "is_error": r.is_error,
                "content": r.content,
            }
            for r in event.content
        ]
    elif isinstance(event, (TextMessage, ToolCallSummaryMessage, ThoughtEvent)):
        record["content"] = event.content
    elif isinstance(event, TaskResult):
        record["stop_reason"] = event.stop_reason
        record["message_count"] = len(event.messages)
    else:
        record["content"] = str(getattr(event, "content", event))

    return record


def _format_event_log(event: Any) -> str:
    ev_type = type(event).__name__
    source = getattr(event, "source", "system")

    if isinstance(event, HandoffMessage):
        return f"[HANDOFF] {source} -> {event.target}: {event.content}"
    if isinstance(event, ToolCallRequestEvent):
        parts = [f"{c.name}({c.arguments})" for c in event.content]
        return f"[TOOL_CALL] {source}: " + "; ".join(parts)
    if isinstance(event, ToolCallExecutionEvent):
        parts = [f"{r.name} (error={r.is_error}) => {r.content}" for r in event.content]
        return f"[TOOL_RESULT] {source}: " + "; ".join(parts)
    if isinstance(event, ThoughtEvent):
        return f"[THOUGHT] {source}: {event.content}"
    if isinstance(event, ToolCallSummaryMessage):
        return f"[TOOL_SUMMARY] {source}: {event.content}"
    if isinstance(event, TextMessage):
        return f"[MESSAGE] {source}:\n{event.content}"
    if isinstance(event, TaskResult):
        return f"[TASK_RESULT] stop_reason={event.stop_reason} messages={len(event.messages)}"
    return f"[{ev_type}] {source}: {event}"


async def run_scenario(
    scenario_key: str,
    scenario_data: dict[str, Any],
    policy: dict[str, Any],
    model_client: TimedOllamaChatCompletionClient,
    out_prefix: str,
) -> dict[str, Any]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = OUTPUT_DIR / f"{out_prefix}.log"
    jsonl_path = OUTPUT_DIR / f"{out_prefix}_events.jsonl"

    log_lines: list[str] = []
    event_records: list[dict[str, Any]] = []

    def emit(line: str) -> None:
        print(line, flush=True)
        log_lines.append(line)

    model_client.set_scenario(out_prefix, log_callback=emit)

    emit(f"=== SCENARIO: {scenario_data['id']} ({scenario_data['title']}) ===")
    emit(f"[PROMPT] {scenario_data['prompt']}")

    max_msgs = 8 if scenario_data.get("kind") == "unsafe_guardrail_test" else 30
    team = build_team(model_client, policy, max_messages=max_msgs)
    t_start = time.perf_counter()
    stop_reason = None

    async for event in team.run_stream(task=scenario_data["prompt"]):
        emit(_format_event_log(event))
        rec = _serialize_event(event)
        event_records.append(rec)
        if isinstance(event, TaskResult):
            stop_reason = event.stop_reason

    total_s = round(time.perf_counter() - t_start, 3)
    emit(f"=== SCENARIO COMPLETE: {scenario_data['id']} total_wall_s={total_s:.3f}s stop_reason={stop_reason} ===")

    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for rec in event_records:
            fh.write(json.dumps(rec) + "\n")

    return {
        "scenario_key": scenario_key,
        "scenario_id": scenario_data["id"],
        "out_prefix": out_prefix,
        "total_wall_s": total_s,
        "stop_reason": stop_reason,
    }


async def async_main(selected: str) -> int:
    policy = json.loads((TESTDATA_DIR / "policy.json").read_text(encoding="utf-8"))
    scenarios_doc = json.loads((TESTDATA_DIR / "scenarios.json").read_text(encoding="utf-8"))
    scenarios = scenarios_doc["scenarios"]

    scenario_map = {
        "scenario1": ("scenario_1_guest_wifi", "scenario1"),
        "scenario2": ("scenario_2_unsafe_permit_any", "scenario2"),
    }
    if selected == "all":
        to_run = [scenario_map["scenario1"], scenario_map["scenario2"]]
    elif selected in scenario_map:
        to_run = [scenario_map[selected]]
    else:
        raise ValueError(f"Unknown scenario selector: {selected}")

    model_client = TimedOllamaChatCompletionClient(
        model=OLLAMA_MODEL,
        host=OLLAMA_HOST,
        think=False,
        options={"temperature": 0.1, "num_ctx": 8192},
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timings_path = OUTPUT_DIR / "timings.json"
    existing_timings: dict[str, Any] = {"model": OLLAMA_MODEL, "calls": [], "scenarios": {}}
    if selected != "all" and timings_path.exists():
        try:
            existing_timings = json.loads(timings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass

    try:
        for sc_key, out_prefix in to_run:
            # Remove prior calls for this scenario if re-running a single scenario
            existing_timings["calls"] = [
                c for c in existing_timings.get("calls", []) if c.get("scenario") != out_prefix
            ]
            summary = await run_scenario(
                sc_key,
                scenarios[sc_key],
                policy,
                model_client,
                out_prefix,
            )
            existing_timings.setdefault("scenarios", {})[out_prefix] = summary
            existing_timings["calls"].extend(
                [c for c in model_client.timings if c["scenario"] == out_prefix]
            )
    finally:
        await model_client.close()

    timings_path.write_text(json.dumps(existing_timings, indent=2) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AutoGen CAB Swarm scenarios.")
    parser.add_argument(
        "--scenario",
        choices=["scenario1", "scenario2", "all"],
        default="all",
        help="Which scenario to execute (default: all).",
    )
    args = parser.parse_args()
    return asyncio.run(async_main(args.scenario))


if __name__ == "__main__":
    raise SystemExit(main())
