#!/usr/bin/env python3
"""Read-only NetOps investigator agent driven by the SuzieQ observability API.
Lab/synthetic data only; the agent NEVER changes anything (SuzieQ is read-only)."""
import os, sys, json, textwrap, urllib.parse, urllib.request
from openai import OpenAI

BASE = os.environ["SQ_BASE"]          # http://127.0.0.1:PORT/api/v2
KEY  = os.environ["SQ_KEY"]
MODEL = os.environ.get("AGENT_MODEL", "gpt-4.1")
NS   = os.environ.get("SQ_NS", "ospf-ibgp")

TABLES = ["device","bgp","ospf","interface","lldp","route","address","path"]
VERBS  = ["show","summarize","assert"]

def sq(table, verb="show", **filters):
    filters.setdefault("namespace", NS)
    q = urllib.parse.urlencode({**filters, "access_token": KEY})
    url = f"{BASE}/{table}/{verb}?{q}"
    with urllib.request.urlopen(url, timeout=40) as r:
        return json.loads(r.read().decode())

# ---- trim large results so tool output stays readable/honest ----
KEEP = {
 "device":["hostname","status","vendor","os","version"],
 "bgp":["hostname","vrf","peer","peerHostname","state","afi","safi","asn","peerAsn","reason"],
 "ospf":["hostname","ifname","peerHostname","adjState","nbrPrio","assertReason"],
 "interface":["hostname","ifname","adminState","state","type","mtu","ipAddressList"],
 "lldp":["hostname","ifname","peerHostname","peerIfname"],
 "address":["hostname","ifname","ipAddressList"],
 "route":["hostname","vrf","prefix","nexthopIps","oifs","protocol"],
 "path":["pathid","hopCount","hostname","iif","oif","nexthopIp","protocol","hopError","mtuMatch"],
}
def trim(table, rows, verb):
    if not isinstance(rows, list): return rows
    if verb=="assert":
        out=[{k:r.get(k) for k in ("hostname","ifname","peer","peerHostname","adjState","state","assert","result","assertReason") if k in r} for r in rows]
        return out
    keep=KEEP.get(table)
    if keep: rows=[{k:r.get(k) for k in keep if k in r} for r in rows]
    return rows

def tool_suzieq(args):
    table=args["table"]; verb=args.get("verb","show")
    filters={k:v for k,v in args.items() if k not in ("table","verb") and v not in (None,"")}
    try:
        rows=sq(table, verb, **filters)
    except Exception as e:
        return {"error": str(e)}
    rows=trim(table, rows, verb)
    note=None
    if isinstance(rows,list) and len(rows)>40:
        note=f"(showing 40 of {len(rows)} rows)"; rows=rows[:40]
    res={"table":table,"verb":verb,"filters":filters,"rowcount":len(rows) if isinstance(rows,list) else 1,"rows":rows}
    if note: res["note"]=note
    return res

TOOLS=[{"type":"function","function":{
  "name":"suzieq",
  "description":"Query the read-only SuzieQ network-observability API over synthetic lab data. Pick a table and a verb. 'assert' validates bgp/ospf/interface health and returns per-item pass/fail with a reason.",
  "parameters":{"type":"object","properties":{
     "table":{"type":"string","enum":TABLES},
     "verb":{"type":"string","enum":VERBS,"default":"show"},
     "hostname":{"type":"string"},"ifname":{"type":"string"},
     "src":{"type":"string"},"dest":{"type":"string"},
     "vrf":{"type":"string"},"state":{"type":"string"}},
   "required":["table"]}}}]

SYS=("You are a READ-ONLY network operations investigator. You can observe network state "
     "ONLY through the SuzieQ API tool. SuzieQ cannot and must not change anything, so you "
     "never apply fixes - you diagnose and RECOMMEND. This is a synthetic lab you own; you only "
     "analyze systems you own or are authorized to test. Work methodically: establish inventory, "
     "run health assertions, then drill into any failure with show commands to find the ROOT CAUSE "
     "with concrete evidence (interface/LLDP state, BGP reason). Assess blast radius. "
     "Finish with a concise findings report: ROOT CAUSE, EVIDENCE, BLAST RADIUS, RECOMMENDED FIX (do not apply).")

def main():
    task=sys.argv[1] if len(sys.argv)>1 else "Audit routing health."
    c=OpenAI()
    msgs=[{"role":"system","content":SYS},{"role":"user","content":task}]
    for step in range(1,14):
        r=c.chat.completions.create(model=MODEL,messages=msgs,tools=TOOLS,temperature=0)
        m=r.choices[0].message
        msgs.append(m.model_dump(exclude_none=True))
        if m.tool_calls:
            for tc in m.tool_calls:
                a=json.loads(tc.function.arguments)
                flt=" ".join(f"{k}={v}" for k,v in a.items() if k not in('table','verb'))
                print(f"\n[agent] suzieq: {a.get('table')} {a.get('verb','show')} {flt}".rstrip())
                out=tool_suzieq(a)
                rc=out.get("rowcount"); 
                print(f"        -> {rc} row(s){' '+out['note'] if out.get('note') else ''}")
                # show a few key rows inline for the transcript
                rows=out.get("rows")
                if isinstance(rows,list):
                    for row in rows[:8]:
                        print("        "+json.dumps(row,separators=(',',':')))
                msgs.append({"role":"tool","tool_call_id":tc.id,"content":json.dumps(out)[:6000]})
        else:
            print("\n===== AGENT FINDINGS =====\n")
            print(m.content)
            return
    print("\n[agent] step budget reached.")

if __name__=="__main__":
    main()
