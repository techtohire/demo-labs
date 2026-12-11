#!/usr/bin/env python3
"""Drive the REAL netmiko_mcp server (stdio) with an MCP client + an LLM.
The LLM troubleshoots a synthetic lab over read-only 'show' commands only.
No real devices: the inventory points at local mock SSH devices on loopback."""
import asyncio, json, os, sys, logging
logging.getLogger('paramiko').setLevel(logging.ERROR)
logging.getLogger('netmiko').setLevel(logging.ERROR)
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
from openai import OpenAI

MODEL = os.environ.get("NETOPS_MODEL", "gpt-4.1")
oai = OpenAI()

TASK = ("Users at BRANCH2 report they cannot reach the data-center LAN (the 198.51.100.0/24 "
        "network behind DC1). Using ONLY read-only show commands on branch2 (and dc1 if useful), "
        "find the root cause and state the specific fix. Work step by step: check the route table "
        "first, then OSPF, then the relevant interface. Prefer use_textfsm for structured output.")

SYS = ("You are a senior network engineer troubleshooting a Cisco IOS lab. You can only run "
       "read-only show commands through the provided tool. Diagnose methodically and, when you "
       "are confident, give a short ROOT CAUSE and the exact FIX command(s). Keep it concise. The device enforces a strict read-only command allow-list, so ALWAYS use full, non-abbreviated IOS commands and full interface names (for example 'show running-config interface GigabitEthernet0/1', never 'show run ... gi0/1'). The permitted read-only commands are exactly: 'show ip route', 'show ip interface brief', 'show ip ospf neighbor', 'show ip ospf interface brief', 'show running-config interface <FullIfName>', and 'show version'. Use only these; do not guess other commands.")

def to_openai_tools(mcp_tools):
    out = []
    for t in mcp_tools:
        out.append({"type": "function", "function": {
            "name": t.name,
            "description": (t.description or "")[:1024],
            "parameters": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {"type": "object", "properties": {}},
        }})
    return out

def trim(s, n=1200):
    s = s if isinstance(s, str) else json.dumps(s)
    return s if len(s) <= n else s[:n] + " ...[trimmed]"

async def main():
    env = dict(os.environ)
    env["NETMIKO_MCP_CONFIG"] = "./lab/lab/netmiko-mcp.yml"
    env["NETMIKO_TOOLS_CFG"] = "./lab/lab/inventory.yml"
    params = StdioServerParameters(command="./lab/venv/bin/netmiko-mcp", args=[], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            print("MCP server tools:", ", ".join(t.name for t in tools))
            oai_tools = to_openai_tools(tools)
            msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": TASK}]
            for step in range(14):
                resp = oai.chat.completions.create(model=MODEL, messages=msgs,
                        tools=oai_tools, tool_choice="auto", temperature=0)
                m = resp.choices[0].message
                msgs.append(m.model_dump(exclude_none=True))
                if not m.tool_calls:
                    print("\n===== AGENT DIAGNOSIS =====\n" + (m.content or ""))
                    break
                for tc in m.tool_calls:
                    args = json.loads(tc.function.arguments or "{}")
                    print(f"\n>>> TOOL  {tc.function.name}  {json.dumps(args)}")
                    res = await session.call_tool(tc.function.name, args)
                    text = "\n".join(getattr(c, "text", "") for c in res.content if getattr(c, "type", "") == "text")
                    print("    <<< " + trim(text, 700).replace("\n", "\n    "))
                    msgs.append({"role": "tool", "tool_call_id": tc.id, "content": text[:4000]})

if __name__ == "__main__":
    asyncio.run(main())
