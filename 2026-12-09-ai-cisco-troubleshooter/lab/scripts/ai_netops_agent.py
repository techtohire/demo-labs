#!/usr/bin/env python3
"""Autonomous AI Cisco Network Troubleshooter (Read-Only Triage -> Approval Gate -> Verified Fix).

Uses qwen2.5-coder:14b (Google Colab L4 GPU via local loopback proxy http://127.0.0.1:11435/v1)
with strictly read-only Cisco IOS + Infrahub inspection tools, human approval gate, rollback plan,
and live post-fix verification on real GNS3 Cisco routers and switches.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request

from cisco_mcp_tools import TOOL_DISPATCH, TOOL_SCHEMAS, apply_approved_fix, run_cisco_show_command

LLM_URL = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11435/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen2.5-coder:14b")

SYSTEM_PROMPT = """You are a senior Cisco NetOps troubleshooting copilot operating inside an isolated RFC 5737 GNS3 lab.
You have strictly READ-ONLY tools to inspect Infrahub (the approved Network Source of Truth) and run Cisco IOS 'show' and 'ping' commands on 4 live devices: core-rtr-01, core-rtr-02, dist-sw-01, access-sw-01.

Available tools:
- list_managed_devices()
- get_infrahub_intent(device="", branch="main")
- run_cisco_show_command(device, command)  # strictly read-only show/ping commands

CRITICAL RULES:
1. On EVERY turn, respond with ONLY ONE JSON object wrapped in ```json ... ```.
2. While investigating, call a tool by returning:
   ```json
   {"tool": "run_cisco_show_command", "args": {"device": "core-rtr-01", "command": "show ip bgp summary"}}
   ```
   Always inspect BOTH Infrahub intent (get_infrahub_intent) AND live Cisco IOS output (run_cisco_show_command) before diagnosing. Never guess.
   - For BGP issues: explicitly check the Neighbor AS column in `show ip bgp summary` AND `show running-config | section router bgp` against `remote_asn` in Infrahub; fix wrong ASN with `router bgp <local_asn>`, `no neighbor <ip> remote-as <wrong>`, `neighbor <ip> remote-as <expected>`.
   - For trunk VLAN issues: check `show interfaces trunk` against Infrahub VLANs and fix with `interface <name>`, `switchport trunk allowed vlan add <vlans>`.
   - For rogue ACL issues: check `show ip access-lists` and `show running-config interface <if>` to see where the ACL is applied, then remove it cleanly in valid Cisco IOS syntax (`interface <if>`, `no ip access-group <NAME> in`, `exit`, `no ip access-list extended <NAME>`) and verify with `ping <ip> source Loopback0 repeat 3`.
3. Once you have proven the exact root cause from real tool output, return the final remediation plan:
   ```json
   {
     "final_plan": {
       "root_cause": "1-2 sentence explanation citing exact device, interface/protocol, observed value vs Infrahub expected value",
       "target_device": "exact hostname to fix (core-rtr-01, core-rtr-02, dist-sw-01, or access-sw-01)",
       "fix_commands": ["exact Cisco IOS global-config mode commands (NO 'configure terminal' or 'end')"],
       "rollback_commands": ["exact Cisco IOS global-config mode commands to revert the fix"],
       "verify_device": "hostname to run post-fix verification on",
       "verify_command": "single read-only Cisco IOS show or ping command proving recovery"
     }
   }
   ```
"""


def chat_call(messages: list[dict]) -> dict:
    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        f"{LLM_URL}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_json_obj(text: str) -> dict | None:
    for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S):
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass
    return None


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--incident", required=True, help="Incident description for the AI copilot")
    p.add_argument("--auto-approve", action="store_true", help="Simulate operator approval after printing plan")
    p.add_argument("--verify-delay", type=int, default=8, help="Seconds to wait before post-fix verification")
    p.add_argument("--max-steps", type=int, default=8)
    args = p.parse_args()

    print(f"=== AI Cisco Troubleshooter | Model: {LLM_MODEL} ===", flush=True)
    print(f"Incident: {args.incident}\n", flush=True)

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": args.incident},
    ]

    t0 = time.monotonic()
    plan = None

    for step in range(1, args.max_steps + 1):
        resp = chat_call(messages)
        msg = resp["choices"][0]["message"]
        content = msg.get("content") or ""
        obj = parse_json_obj(content)
        if not obj:
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": "Please reply with valid JSON wrapped in ```json ... ```."})
            continue

        if "final_plan" in obj and isinstance(obj["final_plan"], dict):
            plan = obj["final_plan"]
            break

        tool_name = obj.get("tool") or obj.get("name")
        tool_args = obj.get("args") or obj.get("arguments") or {}
        if tool_name in TOOL_DISPATCH:
            print(f"[Step {step}] TOOL CALL -> {tool_name}({json.dumps(tool_args)})", flush=True)
            result = TOOL_DISPATCH[tool_name](tool_args)
            if "output" in result:
                preview = result["output"].strip() or "(empty output)"
            elif "error" in result:
                preview = result["error"]
            else:
                preview = f"{len(result.get('devices', []))} device(s) returned from Infrahub"
            first_lines = "\n".join(str(preview).splitlines()[:8])
            print(f"         OBSERVED:\n{first_lines}\n", flush=True)
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "user",
                    "content": f"Tool `{tool_name}` returned:\n```json\n{json.dumps(result)}\n```\nContinue investigating with another tool call, or return `final_plan` if root cause is proven.",
                }
            )
        elif "root_cause" in obj and "target_device" in obj and "fix_commands" in obj:
            plan = obj
            break
        else:
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": f"Unknown tool '{tool_name}'. Allowed tools: {list(TOOL_DISPATCH)}, or return `final_plan`."})

    elapsed = round(time.monotonic() - t0, 1)
    print(f"=== AI Triage Complete in {elapsed}s ===", flush=True)
    if not plan or not plan.get("target_device") or not plan.get("fix_commands"):
        print("Agent did not produce a valid remediation plan.")
        sys.exit(1)

    print(f"Root Cause    : {plan.get('root_cause')}")
    print(f"Target Device : {plan.get('target_device')}")
    print("Proposed Fix  :")
    for c in plan.get("fix_commands", []):
        print(f"  + {c}")
    print("Rollback Plan :")
    for c in plan.get("rollback_commands", []):
        print(f"  - {c}")
    print(f"Verify Check  : [{plan.get('verify_device')}] {plan.get('verify_command')}")

    if not args.auto_approve:
        ans = input("\n[APPROVAL GATE] Apply this fix to the live Cisco device? (yes/no): ").strip().lower()
        approved = ans in ("y", "yes")
    else:
        print("\n[APPROVAL GATE] Operator APPROVED proposed remediation plan.", flush=True)
        approved = True

    if not approved:
        print("Fix declined by operator. No changes applied.")
        return

    res = apply_approved_fix(plan["target_device"], plan["fix_commands"])
    if not res.get("ok"):
        print("Remediation failed:", res)
        sys.exit(1)
    if res.get("ios_warnings"):
        print(f"[IOS SYNTAX WARNING] {res['ios_warnings']}", flush=True)
    print(f"[APPLIED + SAVED] {plan['target_device']} ({res['ip']})", flush=True)

    if args.verify_delay > 0:
        print(f"Waiting {args.verify_delay}s for Cisco control plane convergence...", flush=True)
        time.sleep(args.verify_delay)

    vdev = plan.get("verify_device") or plan["target_device"]
    vcmd = plan.get("verify_command") or "show ip interface brief"
    vres = run_cisco_show_command(vdev, vcmd)
    print(f"\n=== Post-Fix Verification: [{vdev}] {vcmd} ===", flush=True)
    print(vres.get("output") or vres)


if __name__ == "__main__":
    main()
