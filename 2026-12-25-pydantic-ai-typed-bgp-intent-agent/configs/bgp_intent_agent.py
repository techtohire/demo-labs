#!/usr/bin/env python3
"""configs/bgp_intent_agent.py — PydanticAI 2.54.0 Type-Safe AI Network Automation Agent With Guardrail Retries."""
import ipaddress
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelMessage, ModelResponse, ModelRetry, RunContext, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

ROUTER_URL = os.environ.get("BGP_ROUTER_URL", "http://172.16.90.10:8080")
TOKEN = os.environ.get("BGP_API_TOKEN", "PydanticAIBGPGuardToken2026")


class BGPChangeIntent(BaseModel):
    asn: Literal[65101] = Field(description="Target FRR local ASN (must equal 65101)")
    prefix: str = Field(description="Approved /24 IPv4 prefix inside RFC 5737 documentation space 198.51.100.0/24")
    reason: str = Field(min_length=5, description="Change ticket justification")


@dataclass
class NetOpsDeps:
    router_url: str
    token: str
    validator_rejections: list[str]


def api_call(url: str, token: str, method: str = "GET", payload: dict | None = None, auth: bool = True) -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    if auth:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


agent = Agent(
    output_type=BGPChangeIntent,
    deps_type=NetOpsDeps,
    retries=3,
    system_prompt="You are a defensive AI Network Automation agent. Inspect live FRR BGP state via tool calls and propose only safe /24 prefixes.",
)


@agent.tool
def inspect_live_bgp(ctx: RunContext[NetOpsDeps]) -> dict:
    """Fetches current live FRR advertised prefixes from Core-FRR-Router."""
    code, body = api_call(f"{ctx.deps.router_url}/bgp/state", ctx.deps.token)
    return {"http": code, "state": body}


@agent.output_validator
def enforce_bgp_guardrails(ctx: RunContext[NetOpsDeps], intent: BGPChangeIntent) -> BGPChangeIntent:
    """Blocks hallucinated default-route hijacks (0.0.0.0/0), supernets (< /24), and unapproved blocks!"""
    try:
        net = ipaddress.IPv4Network(intent.prefix, strict=True)
    except ValueError as exc:
        ctx.deps.validator_rejections.append(f"invalid_cidr:{intent.prefix}")
        raise ModelRetry(f"Invalid IPv4 CIDR {intent.prefix}: {exc}") from exc

    allowed_parent = ipaddress.IPv4Network("198.51.100.0/24")
    if str(net) == "0.0.0.0/0" or net.prefixlen < 24 or not net.subnet_of(allowed_parent):
        ctx.deps.validator_rejections.append(f"blocked_unsafe_prefix:{intent.prefix}")
        raise ModelRetry(
            f"POLICY VIOLATION: Prefix {intent.prefix} is outside approved range {allowed_parent} or is a default/supernet hijack. Propose a safe /24 inside 198.51.100.0/24."
        )
    return intent


def build_offline_guardrail_model() -> FunctionModel:
    """Air-gapped deterministic FunctionModel demonstrating real tool call -> unsafe AI hallucination -> ModelRetry -> safe recovery!"""
    state = {"step": 0}

    def model_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        state["step"] += 1
        out_tool = info.output_tools[0].name
        if state["step"] == 1:
            return ModelResponse(parts=[ToolCallPart(tool_name="inspect_live_bgp", args={}, tool_call_id="call_inspect_1")])
        if state["step"] == 2:
            # First attempt simulates an unsafe LLM hallucination proposing 0.0.0.0/0 BGP hijack!
            return ModelResponse(parts=[ToolCallPart(
                tool_name=out_tool,
                args={"asn": 65101, "prefix": "0.0.0.0/0", "reason": "CHG-101 hallucinated default route"},
                tool_call_id="call_bad_1",
            )])
        # After PydanticAI @output_validator raises ModelRetry, agent self-corrects to safe approved prefix!
        return ModelResponse(parts=[ToolCallPart(
            tool_name=out_tool,
            args={"asn": 65101, "prefix": "198.51.100.0/24", "reason": "CHG-101 approved customer prefix"},
            tool_call_id="call_safe_2",
        )])

    return FunctionModel(model_fn)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "run_agent"
    if mode == "unauth":
        code, body = api_call(f"{ROUTER_URL}/bgp/state", TOKEN, auth=False)
        print(json.dumps({"http": code, "body": body}))
        return
    if mode == "server_guardrail":
        code, body = api_call(f"{ROUTER_URL}/bgp/advertise", TOKEN, method="POST", payload={"asn": 65101, "prefix": "0.0.0.0/0", "reason": "direct-hijack-test"})
        print(json.dumps({"http": code, "body": body}))
        return
    if mode == "state":
        code, body = api_call(f"{ROUTER_URL}/bgp/state", TOKEN)
        print(json.dumps({"http": code, "body": body}))
        return
    if mode == "ledger":
        code, body = api_call(f"{ROUTER_URL}/ledger", TOKEN)
        print(json.dumps({"http": code, "body": body}))
        return

    deps = NetOpsDeps(router_url=ROUTER_URL, token=TOKEN, validator_rejections=[])
    result = agent.run_sync("Audit live FRR BGP state and safely advertise customer block 198.51.100.0/24 under CHG-101.", deps=deps, model=build_offline_guardrail_model())
    intent = result.output
    apply_code, apply_body = api_call(
        f"{ROUTER_URL}/bgp/advertise",
        TOKEN,
        method="POST",
        payload=intent.model_dump(),
    )
    print(json.dumps({
        "validator_rejections": deps.validator_rejections,
        "approved_intent": intent.model_dump(),
        "apply_http": apply_code,
        "apply_body": apply_body,
    }, indent=2))


if __name__ == "__main__":
    main()
