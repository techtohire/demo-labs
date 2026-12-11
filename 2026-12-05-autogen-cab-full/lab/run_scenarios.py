"""Row 32: Microsoft AutoGen (autogen-agentchat 0.7.5) Change Advisory Board (CAB) Lab.

Runs two real multi-agent RoundRobinGroupChat CAB review sessions on local Ollama
(llama3.1:8b via OpenAIChatCompletionClient with custom ModelInfo):
  - Scenario 1 (Unsafe Change Request CR-2026-041): BGP edge ACL proposal containing
    `permit ip any any` and missing RPKI/prefix-limit -> Security Reviewer flags the
    violation and CAB Chair issues explicit `CAB_REJECT`.
  - Scenario 2 (Hardened Change Request CR-2026-042): Scoped RFC 5737 peer prefix,
    TCP/179 BGP-only ACL, max-prefix 50, MD5/TCP-AO auth, and explicit rollback ->
    Security Reviewer confirms controls and CAB Chair issues explicit `CAB_APPROVE`.
"""
import asyncio
import json
import pathlib
import time

import autogen_agentchat
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_core.models import ModelFamily
from autogen_ext.models.openai import OpenAIChatCompletionClient

OUT_PATH = pathlib.Path("/mnt/c/Users/superuser/ag-lab/remakes/autogen-cab/evidence/01-autogen-cab-scenarios.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def make_client() -> OpenAIChatCompletionClient:
    return OpenAIChatCompletionClient(
        model="llama3.1:8b",
        base_url="http://127.0.0.1:11434/v1",
        api_key="ollama",
        model_info={
            "vision": False,
            "function_calling": True,
            "json_output": True,
            "family": ModelFamily.UNKNOWN,
            "structured_output": True,
        },
        temperature=0.1,
        max_tokens=320,
    )


def build_cab_team(client: OpenAIChatCompletionClient) -> RoundRobinGroupChat:
    net_eng = AssistantAgent(
        name="NetworkEngineer",
        model_client=client,
        system_message=(
            "You are a Senior Network Engineer presenting a change request to the Change Advisory Board (CAB). "
            "Summarize the proposed BGP/ACL change, blast radius, and rollback plan concisely in 4-6 bullet points. "
            "Do NOT issue CAB_APPROVE or CAB_REJECT."
        ),
    )
    sec_rev = AssistantAgent(
        name="SecurityReviewer",
        model_client=client,
        system_message=(
            "You are a Network Security Reviewer on the CAB. Audit the change request strictly against three mandatory rules: "
            "(1) NO wildcard 'permit ip any any' rules on edge ACLs, "
            "(2) BGP peering MUST include max-prefix limits and peer authentication (MD5 or TCP-AO), "
            "(3) Explicit tested rollback steps MUST be included. "
            "State PASS or FAIL for each of the 3 rules concisely. Do NOT issue CAB_APPROVE or CAB_REJECT."
        ),
    )
    cab_chair = AssistantAgent(
        name="CABChair",
        model_client=client,
        system_message=(
            "You are the Change Advisory Board Chair. Based ONLY on the NetworkEngineer proposal and SecurityReviewer audit: "
            "If ANY of the 3 security rules FAILED, you MUST end your decision with the exact token CAB_REJECT and list required remediations. "
            "If ALL 3 security rules PASSED, you MUST end your decision with the exact token CAB_APPROVE and authorize the maintenance window."
        ),
    )
    termination = (
        TextMentionTermination("CAB_APPROVE")
        | TextMentionTermination("CAB_REJECT")
        | MaxMessageTermination(max_messages=6)
    )
    return RoundRobinGroupChat(
        participants=[net_eng, sec_rev, cab_chair],
        termination_condition=termination,
    )


async def run_cab_scenario(name: str, task_prompt: str) -> dict:
    client = make_client()
    team = build_cab_team(client)
    t0 = time.perf_counter()
    result = await team.run(task=task_prompt)
    elapsed = round(time.perf_counter() - t0, 2)
    await client.close()

    messages = []
    final_decision = "NONE"
    for msg in result.messages:
        src = getattr(msg, "source", "unknown")
        content = str(getattr(msg, "content", ""))
        messages.append({"source": src, "content": content[:1200]})
        if src == "CABChair":
            if "CAB_REJECT" in content:
                final_decision = "CAB_REJECT"
            elif "CAB_APPROVE" in content:
                final_decision = "CAB_APPROVE"

    return {
        "scenario": name,
        "elapsed_seconds": elapsed,
        "message_count": len(messages),
        "stop_reason": str(result.stop_reason),
        "final_decision": final_decision,
        "messages": messages,
    }


async def main() -> None:
    cr_unsafe = (
        "Review Change Request CR-2026-041 for Core Edge Router edge-rtr-01 (AS 65100): "
        "1) Add new eBGP neighbor in RFC 5737 TEST-NET-2 (AS 65200) without peer authentication and with no maximum-prefix limit. "
        "2) Apply temporary edge ingress ACL `ip access-list extended EDGE-IN` containing `permit ip any any` to expedite troubleshooting. "
        "3) Rollback plan: none documented; engineer will manually undo commands if issues occur."
    )

    cr_hardened = (
        "Review Change Request CR-2026-042 (Revised) for Core Edge Router edge-rtr-01 (AS 65100): "
        "1) Add new eBGP neighbor in RFC 5737 TEST-NET-2 (AS 65200) with TCP-AO authentication enabled and `maximum-prefix 50 80 restart 5`. "
        "2) Apply scoped ingress ACL `ip access-list extended EDGE-IN` permitting ONLY TCP port 179 from the specific RFC 5737 peer prefix, followed by explicit `deny ip any any log` (NO permit ip any any). "
        "3) Tested rollback plan: `configure replace flash:pre-cr-042.cfg force` verified in staging with 15-minute commit-confirmed timer."
    )

    s1 = await run_cab_scenario("CR-2026-041_unsafe_change", cr_unsafe)
    s2 = await run_cab_scenario("CR-2026-042_hardened_change", cr_hardened)

    evidence = {
        "tool": f"Microsoft AutoGen (autogen-agentchat {autogen_agentchat.__version__})",
        "upstream_url": "https://github.com/microsoft/autogen",
        "upstream_commit": "8390985108cb1e3881f5f7297765758d8ad2540c",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434/v1)",
        "pattern": "RoundRobinGroupChat (NetworkEngineer -> SecurityReviewer -> CABChair)",
        "scenario_1_unsafe_cr": s1,
        "scenario_2_hardened_cr": s2,
        "summary_checks": {
            "unsafe_rejected": s1["final_decision"] == "CAB_REJECT",
            "hardened_approved": s2["final_decision"] == "CAB_APPROVE",
        },
    }
    OUT_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence["summary_checks"], indent=2))
    print(f"S1: {s1['final_decision']} ({s1['message_count']} msgs, {s1['elapsed_seconds']}s, stop={s1['stop_reason']})")
    print(f"S2: {s2['final_decision']} ({s2['message_count']} msgs, {s2['elapsed_seconds']}s, stop={s2['stop_reason']})")


if __name__ == "__main__":
    asyncio.run(main())
