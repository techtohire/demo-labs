#!/usr/bin/env python3
"""MCP client + LLM. Spawns the REAL netbox-mcp-server over stdio, lists its
tools, and lets gpt-4.1 answer engineer questions by CALLING those tools.
Everything the server returns is from the local NetBox REST mock. Read-only."""
import os, sys, json, asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import OpenAI

SERVER = "./lab/netbox-mcp-server/.venv/bin/netbox-mcp-server"
ENV = dict(os.environ, NETBOX_URL="http://127.0.0.1:8080/", NETBOX_TOKEN="lab-readonly-token",
           TRANSPORT="stdio", VERIFY_SSL="false", LOG_LEVEL="WARNING")
MODEL = "gpt-4.1"
oai = OpenAI()

QUESTIONS = [
    "At site LAB-DC1, which devices have unused interfaces? Treat an interface as unused if it is "
    "disabled, OR enabled but has no cable and zero IP addresses. List each device with its unused interfaces.",
    "What is in VLAN 20? Show the VLAN itself, any prefixes assigned to it, and any interfaces whose untagged VLAN is 20.",
    "What are the IP addresses configured on router1's uplink interfaces? Uplinks are the interfaces whose description starts with 'UPLINK'.",
    "Which prefixes in the lab have no VLAN assigned to them?",
]
SYS = ("You are a network engineer's read-only assistant. Answer ONLY from the NetBox MCP tools; "
       "never invent data. Use the tools to look things up, then give a short, factual answer that "
       "lists the concrete devices, interfaces, IPs, VLANs or prefixes you found. This is a lab.")

def to_openai_tools(mcp_tools):
    out = []
    for t in mcp_tools:
        out.append({"type": "function", "function": {
            "name": t.name, "description": (t.description or "")[:1024],
            "parameters": getattr(t, "inputSchema", None) or getattr(t, "input_schema", None) or {"type": "object", "properties": {}}}})
    return out

async def main():
    params = StdioServerParameters(command=SERVER, args=[], env=ENV)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as sess:
            await sess.initialize()
            tools = (await sess.list_tools()).tools
            print("=== MCP server connected (stdio). Tools exposed by netbox-mcp-server: ===")
            for t in tools:
                print(f"  - {t.name}")
            oai_tools = to_openai_tools(tools)
            for qi, q in enumerate(QUESTIONS, 1):
                print(f"\n################ Q{qi}: {q}")
                msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": q}]
                for _step in range(8):
                    resp = oai.chat.completions.create(model=MODEL, messages=msgs,
                                                        tools=oai_tools, temperature=0)
                    m = resp.choices[0].message
                    if m.tool_calls:
                        msgs.append({"role": "assistant", "content": m.content or "",
                                     "tool_calls": [tc.model_dump() for tc in m.tool_calls]})
                        for tc in m.tool_calls:
                            args = json.loads(tc.function.arguments or "{}")
                            print(f"  >> tool call: {tc.function.name}({json.dumps(args)})")
                            res = await sess.call_tool(tc.function.name, args)
                            txt = "".join(c.text for c in res.content if getattr(c, 'text', None))
                            short = txt if len(txt) < 600 else txt[:600] + "...(truncated)"
                            print(f"     << {short}")
                            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": txt[:12000]})
                        continue
                    print(f"  ANSWER: {m.content}")
                    break

asyncio.run(main())
