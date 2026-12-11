#!/usr/bin/env python3
"""NetOps observability agent: a gpt-4.1 agent that connects to grafana/mcp-grafana (Grafana's
official MCP server) over stdio and, using ONLY its MCP tools against a real local Grafana OSS +
Prometheus on loopback, finds a congested uplink, correlates discards with utilization, creates a
dashboard annotation at the congestion onset, and builds a 'Uplink health' dashboard.

All Grafana/Prometheus data is a SYNTHETIC lab (made-up interface/BGP metrics, RFC5737 addressing)
on 127.0.0.1. Every tool call and result shown is real captured output from mcp-grafana + Grafana."""
import asyncio, os, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import OpenAI

TOK = open("data/grafana_token.txt").read().strip()
client = OpenAI(); MODEL = "gpt-4.1"
EXPOSE = ["list_datasources","query_prometheus","create_annotation","get_annotations",
          "search_dashboards","get_dashboard_by_uid","update_dashboard"]

SYSTEM = """You are a network observability engineer. You work ONLY through the Grafana MCP tools
provided; you have no other access. The Grafana instance has one Prometheus datasource holding
synthetic interface and BGP metrics for a small lab (edge routers). Metrics of interest:
  interface_utilization_ratio{router,interface,role}   (gauge, 0..1)
  interface_output_discards_total{router,interface,role}  (counter)
  bgp_peer_up / bgp_peer_prefixes_received{router,peer,asn}

Do the following, narrating your reasoning briefly at each step:
1. Find the Prometheus datasource UID (list_datasources).
2. Find the NOISIEST interface: query interface_utilization_ratio across interfaces and identify the
   one that is congested (near saturation). Confirm which router/interface.
3. CORRELATE: run range queries (queryType 'range', last ~1h, stepSeconds 60) for that interface's
   utilization AND for rate(interface_output_discards_total[5m]). Confirm discards rise as
   utilization approaches saturation, and find roughly WHEN the congestion began (the onset).
4. Create an annotation (create_annotation) at the onset time (epoch MILLISECONDS) describing the
   finding, with tag 'uplink-health'.
5. Build a NEW dashboard titled 'Uplink health' (update_dashboard with a full `dashboard` JSON).
   Include two timeseries panels for the congested interface: (a) utilization %, (b) discards/sec
   = rate(interface_output_discards_total[5m]). Each panel target needs
   datasource {"type":"prometheus","uid":"<the prom uid>"} and an `expr`. Use schemaVersion 39,
   a unique uid (e.g. 'uplink-health'), gridPos for layout, and set the dashboard annotations list
   to include the built-in. Keep it minimal but valid.
6. Confirm the dashboard was created (report its uid/url), then write a short summary of the
   finding (which interface, the utilization + discards evidence, the onset time).
When done, stop (no more tool calls)."""

def to_oai(tool):
    md = tool.model_dump()
    return {"type":"function","function":{"name":tool.name,
            "description":(tool.description or "")[:1000],
            "parameters":md["input_schema"]}}

def shorten(s, n=1200):
    s = s if isinstance(s,str) else json.dumps(s)
    return s if len(s)<=n else s[:n]+f"... [+{len(s)-n} chars]"

async def main():
    params = StdioServerParameters(command="./bin/mcp-grafana", args=["-t","stdio"],
        env={**os.environ,"GRAFANA_URL":"http://127.0.0.1:3000",
             "GRAFANA_SERVICE_ACCOUNT_TOKEN":TOK,"GRAFANA_API_KEY":TOK})
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            all_tools = {t.name:t for t in (await s.list_tools()).tools}
            tools = [to_oai(all_tools[n]) for n in EXPOSE if n in all_tools]
            print("="*72); print("NetOps OBSERVABILITY AGENT (gpt-4.1 via grafana/mcp-grafana)")
            print("Synthetic lab: Grafana OSS + Prometheus on 127.0.0.1; made-up metrics (RFC5737).")
            print(f"MCP tools exposed: {', '.join(n for n in EXPOSE if n in all_tools)}")
            print("="*72, flush=True)
            msgs=[{"role":"system","content":SYSTEM},
                  {"role":"user","content":"Investigate uplink health across the edge routers, annotate the onset, and build the 'Uplink health' dashboard."}]
            for turn in range(16):
                resp=client.chat.completions.create(model=MODEL,messages=msgs,tools=tools,temperature=0.1)
                m=resp.choices[0].message; msgs.append(m.model_dump(exclude_none=True))
                if m.content: print("\n[agent]",m.content.strip(),flush=True)
                if not m.tool_calls:
                    print("\n"+"="*72+"\n[agent] DONE.",flush=True); break
                for tc in m.tool_calls:
                    args=json.loads(tc.function.arguments)
                    disp={k:(v if k!="dashboard" else "<dashboard JSON: title=%r panels=%d>"%(v.get("title"),len(v.get("panels",[])))) for k,v in args.items()}
                    print(f"\n[tool-call] {tc.function.name}({json.dumps(disp)[:300]})",flush=True)
                    try:
                        res=await s.call_tool(tc.function.name,args)
                        txt="\n".join(c.text for c in res.content if getattr(c,'text',None))
                    except Exception as e:
                        txt=f"ERROR: {e}"
                    print("[result]",shorten(txt,700),flush=True)
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":shorten(txt,4000)})
            else:
                print("[warn] turn limit",flush=True)
asyncio.run(main())
