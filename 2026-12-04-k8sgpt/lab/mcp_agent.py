#!/usr/bin/env python3
"""An SRE assistant (gpt-4.1) that connects to k8sgpt's OWN MCP server (k8sgpt serve --mcp) over
streamable HTTP and triages the lab cluster using ONLY k8sgpt's MCP tools. Everything runs against
a real envtest control plane on loopback with synthetic broken resources (lab only)."""
import asyncio, json
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from openai import OpenAI
client=OpenAI(); MODEL="gpt-4.1"
SYSTEM=("You are an SRE assistant. You can ONLY act through the k8sgpt MCP tools provided (this is "
 "k8sgpt's own MCP server against a lab Kubernetes cluster). Answer the user's question by calling "
 "tools: run analyze on the namespace, then use get-resource / list-resources to dig into specific "
 "objects. Be concise and cite what the tools returned. When you have enough, give a short triage "
 "summary. Stop calling tools once you can answer.")
def to_oai(t):
    md=t.model_dump()
    return {"type":"function","function":{"name":t.name,"description":(t.description or "")[:300],
            "parameters":md.get("input_schema") or {"type":"object","properties":{}}}}
def short(s,n=900):
    s=s if isinstance(s,str) else json.dumps(s)
    return s if len(s)<=n else s[:n]+f"... [+{len(s)-n}]"
async def main():
    async with streamable_http_client("http://127.0.0.1:8089/mcp") as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            tools=[to_oai(t) for t in (await s.list_tools()).tools]
            print("="*72); print("SRE AGENT (gpt-4.1) via k8sgpt's OWN MCP server  [lab envtest cluster, loopback]")
            print("MCP tools:", ", ".join(t["function"]["name"] for t in tools)); print("="*72,flush=True)
            Q=("Triage the 'edge' namespace: run an analysis, list the top issues, and explain "
               "specifically WHY the 'api' Deployment has no running pods. Use the k8sgpt tools.")
            print("\n[user]",Q,flush=True)
            msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":Q}]
            for _ in range(8):
                resp=client.chat.completions.create(model=MODEL,messages=msgs,tools=tools,temperature=0.1)
                m=resp.choices[0].message; msgs.append(m.model_dump(exclude_none=True))
                if m.content: print("\n[agent]",m.content.strip(),flush=True)
                if not m.tool_calls: print("\n"+"="*72+"\n[agent] DONE.",flush=True); break
                for tc in m.tool_calls:
                    args=json.loads(tc.function.arguments)
                    print(f"\n[mcp-call] {tc.function.name}({json.dumps(args)[:160]})",flush=True)
                    try:
                        res=await s.call_tool(tc.function.name,args)
                        txt="\n".join(c.text for c in res.content if getattr(c,'text',None))
                    except Exception as e: txt=f"ERROR: {e}"
                    print("[result]",short(txt,500),flush=True)
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":short(txt,3000)})
asyncio.run(main())
