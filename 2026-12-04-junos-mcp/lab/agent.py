import asyncio, json, os, sys, datetime
from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO = "./lab/repo"
SHIM = "./lab/lab/shim"
PYBIN = "./lab/jvenv/bin/python"
LOG = open("./lab/lab/out/agent_run.log", "w")

def log(*a):
    s = " ".join(str(x) for x in a)
    print(s); LOG.write(s + "\n"); LOG.flush()

STANDARD = """\
COMPANY EDGE-ROUTER HARDENING BASELINE (audit standard):
 S1. Every external BGP group MUST set an authentication-key (TCP MD5/AO).
 S2. Every external BGP group MUST enable bfd-liveness-detection.
 S3. The lo0.0 input filter 'protect-re' MUST restrict SSH to the approved
     management prefix 203.0.113.0/24 (never 0.0.0.0/0).
 S4. 'protect-re' MUST end with an explicit discard term that counts and logs
     (a 'deny-all' term with: then count, then log, then discard).
"""

SYS = f"""You are a senior network engineer auditing two Juniper MX edge routers
(edge1 = mx-core-a, edge2 = mx-core-b) through the Junos MCP server.

{STANDARD}
Work in this order and keep going until done:
 1. Call get_router_list to confirm the inventory.
 2. For EACH router call get_junos_config and audit protocols bgp + the
    firewall 'protect-re' filter against S1-S4. List every pass/fail per router.
 3. For any router that deviates, build a Junos 'set/delete' config that fixes
    ONLY the gaps, then call load_and_commit_config with dry_run=true to review
    the diff and commit-check.
 4. If the dry run passes, call load_and_commit_config again with
    confirm_timeout_mins=5 (a safety commit-confirmed), review the change with
    junos_config_diff, then call confirm_commit to make it permanent.
 5. Re-run get_junos_config on the fixed router and confirm S1-S4 now all pass.
Finish with a short before/after compliance summary. Be concise in tool args."""

def to_openai_tools(mcp_tools):
    out = []
    for t in mcp_tools:
        schema = getattr(t, "inputSchema", None) or getattr(t, "input_schema", None) or {"type": "object", "properties": {}}
        out.append({"type": "function", "function": {
            "name": t.name, "description": (t.description or "")[:1024], "parameters": schema}})
    return out

async def main():
    params = StdioServerParameters(
        command=PYBIN, args=["jmcp.py", "-f", "./lab/lab/devices.json", "-t", "stdio"],
        cwd=REPO, env={**os.environ, "PYTHONPATH": SHIM})
    client = OpenAI()
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            log("== MCP server connected. tools:", ", ".join(t.name for t in tools))
            oai_tools = to_openai_tools(tools)
            msgs = [{"role": "system", "content": SYS},
                    {"role": "user", "content": "Audit edge1 and edge2 against the baseline and remediate any gaps using a reviewed commit-confirmed change."}]
            for step in range(26):
                resp = client.chat.completions.create(model="gpt-4.1", messages=msgs, tools=oai_tools, temperature=0)
                m = resp.choices[0].message
                msgs.append(m.model_dump(exclude_none=True))
                if m.content:
                    log(f"\n[gpt-4.1] {m.content}")
                if not m.tool_calls:
                    log("\n== agent finished =="); break
                for tc in m.tool_calls:
                    args = json.loads(tc.function.arguments or "{}")
                    log(f"\n-> {tc.function.name}({json.dumps(args)})")
                    res = await session.call_tool(tc.function.name, args)
                    text = "\n".join(c.text for c in res.content if getattr(c, 'type', '') == 'text')
                    log(text if len(text) < 4000 else text[:4000] + " ...[truncated]")
                    msgs.append({"role": "tool", "tool_call_id": tc.id, "content": text})
    LOG.close()

asyncio.run(main())
