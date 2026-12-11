"""SOC analyst agent: gpt-4o acting as an MCP client against the UNMODIFIED
splunk/splunk-mcp-server2, which talks to a DISCLOSED mock Splunk REST backend seeded
with SYNTHETIC logs on loopback (no real data). The agent triages a fired detection,
investigates, maps to MITRE ATT&CK, recommends containment, and writes a report."""
import asyncio, os, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import OpenAI

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY_BIN=os.path.join(ROOT,"svenv/bin/python")
oai=OpenAI()
MODEL="gpt-4o"

SYSTEM=("You are a Tier-2 SOC analyst working an incident in Splunk. A scheduled detection just fired. "
 "Use ONLY the provided Splunk MCP tools to query the SIEM; never invent events. Work the case in clear stages, "
 "narrating briefly before each tool call: (1) TRIAGE the fired alert, (2) INVESTIGATE and pivot across data "
 "sources to build the attack chain, (3) MAP each observed behavior to a specific MITRE ATT&CK technique ID, "
 "(4) give CONTAINMENT and remediation recommendations, (5) write a concise INCIDENT REPORT (summary, timeline, "
 "affected assets, ATT&CK techniques, severity, recommendations). Prefer small targeted SPL searches. "
 "This is an authorized lab on synthetic data. When done, end with a line: INVESTIGATION COMPLETE.")

ALERT=("ALERT FIRED: saved search 'Brute Force - Successful Logon After Repeated Failures' triggered at "
 "2026-12-04 13:14 PST. Host FIN-WS-07. Begin triage. Available indexes include wineventlog (Windows Security) "
 "and sysmon. Investigate thoroughly, then report.")

def to_openai(tools):
    out=[]
    for t in tools:
        out.append({"type":"function","function":{"name":t.name,"description":(t.description or "")[:1024],
            "parameters":t.inputSchema or {"type":"object","properties":{}}}})
    return out

async def main():
    env=dict(os.environ, TRANSPORT="stdio", SPLUNK_HOST="127.0.0.1", SPLUNK_PORT="8089",
             SPLUNK_TOKEN="lab", VERIFY_SSL="false", SPL_RISK_TOLERANCE="100")
    params=StdioServerParameters(command=PY_BIN, args=["server.py"], env=env,
             cwd=os.path.join(ROOT,"repo/python"))
    log=open(os.path.join(ROOT,"out/soc_run.log"),"w")
    def emit(s=""):
        print(s); log.write(s+"\n"); log.flush(); sys.stdout.flush()
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            mtools=(await s.list_tools()).tools
            emit("="*78)
            emit("SOC ANALYST AGENT  |  model=gpt-4o  |  SIEM: Splunk MCP (splunk-mcp-server2)")
            emit("DISCLOSED LAB: synthetic logs in a mock Splunk REST backend on 127.0.0.1:8089")
            emit("Authorized engagement on data we own. No real systems or data involved.")
            emit("MCP tools exposed: "+", ".join(t.name for t in mtools))
            emit("="*78+"\n")
            tools=to_openai(mtools)
            msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":ALERT}]
            for step in range(16):
                resp=oai.chat.completions.create(model=MODEL,messages=msgs,tools=tools,temperature=0.2)
                m=resp.choices[0].message
                if m.content:
                    emit("┌─ ANALYST ───────────────────────────────────────────────────────────────")
                    for line in m.content.splitlines(): emit("│ "+line)
                    emit("└"+"─"*75)
                msgs.append({"role":"assistant","content":m.content or "",
                    "tool_calls":[{"id":tc.id,"type":"function","function":{"name":tc.function.name,"arguments":tc.function.arguments}} for tc in (m.tool_calls or [])] or None})
                if not m.tool_calls:
                    if m.content and "INVESTIGATION COMPLETE" in m.content: break
                    continue
                for tc in m.tool_calls:
                    args=json.loads(tc.function.arguments or "{}")
                    emit(f"  ▶ splunk.{tc.function.name}({json.dumps(args)})")
                    res=await s.call_tool(tc.function.name,args)
                    txt=res.content[0].text if res.content else "{}"
                    for line in txt.splitlines()[:30]: emit("    "+line)
                    emit("")
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":txt[:6000]})
            emit("\n[done] SOC investigation transcript complete.")
    log.close()

asyncio.run(main())
