#!/usr/bin/env python3
"""Read-only SuzieQ investigator - parametric scenarios with transcript + usage capture."""
import os, sys, json, urllib.parse, urllib.request, time
from openai import OpenAI
BASE=os.environ["SQ_BASE"]; KEY=os.environ["SQ_KEY"]
MODEL=os.environ.get("AGENT_MODEL","gpt-4.1"); NS=os.environ.get("SQ_NS","ospf-ibgp")
TABLES=["device","bgp","ospf","interface","lldp","route","address","path"]; VERBS=["show","summarize","assert"]
def sq(table,verb="show",**f):
    f.setdefault("namespace",NS)
    q=urllib.parse.urlencode({**f,"access_token":KEY})
    with urllib.request.urlopen(f"{BASE}/{table}/{verb}?{q}",timeout=40) as r:
        return json.loads(r.read().decode())
KEEP={"device":["hostname","status","vendor","os","version"],
 "bgp":["hostname","vrf","peer","peerHostname","state","afi","safi","asn","peerAsn","reason"],
 "ospf":["hostname","ifname","peerHostname","adjState","nbrPrio","assertReason"],
 "interface":["hostname","ifname","adminState","state","type","mtu","ipAddressList"],
 "lldp":["hostname","ifname","peerHostname","peerIfname"],
 "address":["hostname","ifname","ipAddressList"],
 "route":["hostname","vrf","prefix","nexthopIps","oifs","protocol"],
 "path":["pathid","hopCount","hostname","iif","oif","nexthopIp","protocol","hopError","mtuMatch"]}
def trim(table,rows,verb):
    if not isinstance(rows,list): return rows
    if verb=="assert":
        return [{k:r.get(k) for k in ("hostname","ifname","peer","peerHostname","adjState","state","assert","result","assertReason") if k in r} for r in rows]
    keep=KEEP.get(table)
    if keep: rows=[{k:r.get(k) for k in keep if k in r} for r in rows]
    return rows
def tool_suzieq(args):
    table=args["table"]; verb=args.get("verb","show")
    filters={k:v for k,v in args.items() if k not in ("table","verb") and v not in (None,"")}
    try: rows=sq(table,verb,**filters)
    except Exception as e: return {"error":str(e)}
    rows=trim(table,rows,verb); note=None
    if isinstance(rows,list) and len(rows)>40: note=f"(showing 40 of {len(rows)} rows)"; rows=rows[:40]
    res={"table":table,"verb":verb,"filters":filters,"rowcount":len(rows) if isinstance(rows,list) else 1,"rows":rows}
    if note: res["note"]=note
    return res
TOOLS=[{"type":"function","function":{"name":"suzieq",
  "description":"Query the read-only SuzieQ network-observability API over synthetic lab data. Pick a table and a verb. 'assert' validates bgp/ospf/interface health and returns per-item pass/fail with a reason.",
  "parameters":{"type":"object","properties":{
     "table":{"type":"string","enum":TABLES},"verb":{"type":"string","enum":VERBS,"default":"show"},
     "hostname":{"type":"string"},"ifname":{"type":"string"},"src":{"type":"string"},"dest":{"type":"string"},
     "vrf":{"type":"string"},"state":{"type":"string"}},"required":["table"]}}}]
SYS=("You are a READ-ONLY network operations investigator. You can observe network state ONLY through the "
 "SuzieQ API tool. SuzieQ cannot and must not change anything, so you never apply fixes - you diagnose and "
 "RECOMMEND. This is a synthetic lab you own; you only analyze systems you own or are authorized to test. "
 "Work methodically: establish inventory, run health assertions, then drill into any failure with show "
 "commands to find the ROOT CAUSE with concrete evidence (interface/LLDP state, BGP reason). Assess blast "
 "radius. Finish with a concise findings report: ROOT CAUSE, EVIDENCE, BLAST RADIUS, RECOMMENDED FIX (do not apply).")
SCEN={
 "s1":"Give me a read-only inventory and health overview of this fabric: how many devices and of what kind, "
      "and the overall OSPF and BGP session health. Do NOT change anything; summarize what is healthy and flag anything that is not.",
 "s2":"Audit routing health in this fabric and isolate any routing fault. Run the health assertions, and for any "
      "failure drill in to find the ROOT CAUSE with concrete evidence, assess the blast radius, and recommend a fix. Change nothing.",
 "s3":"A user on server101 reports intermittent reachability to server104. Using read-only observability only, "
      "trace the end-to-end path between them, determine whether any routing fault affects this path, quantify the "
      "blast radius, and state whether reachability currently holds and why. Recommend a fix but do not apply it.",
}
def main():
    sc=sys.argv[1] if len(sys.argv)>1 else "s2"; task=SCEN[sc]
    c=OpenAI(); msgs=[{"role":"system","content":SYS},{"role":"user","content":task}]
    transcript=[]; usage={"requests":0,"input_tokens":0,"output_tokens":0}
    t0=time.time()
    for step in range(1,15):
        r=c.chat.completions.create(model=MODEL,messages=msgs,tools=TOOLS,temperature=0)
        u=r.usage; usage["requests"]+=1; usage["input_tokens"]+=u.prompt_tokens; usage["output_tokens"]+=u.completion_tokens
        m=r.choices[0].message; msgs.append(m.model_dump(exclude_none=True))
        if m.tool_calls:
            for tc in m.tool_calls:
                a=json.loads(tc.function.arguments)
                flt=" ".join(f"{k}={v}" for k,v in a.items() if k not in('table','verb'))
                call=f"{a.get('table')} {a.get('verb','show')} {flt}".rstrip()
                out=tool_suzieq(a)
                print(f"[agent] suzieq: {call}  -> {out.get('rowcount')} row(s){' '+out['note'] if out.get('note') else ''}")
                transcript.append({"step":step,"call":call,"args":a,"rowcount":out.get("rowcount"),"rows":out.get("rows"),"note":out.get("note")})
                msgs.append({"role":"tool","tool_call_id":tc.id,"content":json.dumps(out)[:6000]})
        else:
            dt=time.time()-t0
            usage["cost_usd"]=round(usage["input_tokens"]/1e6*2.0+usage["output_tokens"]/1e6*8.0,4)
            findings=m.content
            print("\n===== AGENT FINDINGS =====\n"); print(findings)
            rec={"scenario":sc,"task":task,"tool_calls":transcript,"findings":findings,"usage":usage,"elapsed_s":round(dt,1),"steps":step}
            os.makedirs("out",exist_ok=True); json.dump(rec,open(f"out/{sc}.json","w"),indent=1)
            print(f"\nwrote out/{sc}.json  tool_calls={len(transcript)} steps={step} usage={usage} elapsed={dt:.1f}s")
            return
    print("[agent] step budget reached.")
if __name__=="__main__": main()
