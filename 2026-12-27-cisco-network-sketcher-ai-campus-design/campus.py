"""A small, constrained MCP client. Run from the folder containing cisco."""
import asyncio, ipaddress, json, os, re, sys, time, urllib.request
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

folder = Path(os.getenv("DESIGN_DIR", "design")).resolve()
master = "[MASTER]Campus.nsm"
model = "qwen4-uncensored:latest"
prompt = ("Plan one campus with two routers and one switch. Use names of four to eight letters. "
          "Give each router a cable to the switch. Use one local group, number 10. "
          "Choose short names, ports and two addresses in one private /24 network.")
fields = ["left", "switch", "right", "left_address", "right_address",
          "left_port", "switch_left", "switch_right", "right_port", "group"]
schema = dict(type="object", properties={key:{"type":"string"} for key in fields},
              required=fields, additionalProperties=False)

def validate(plan):
    if set(plan) != set(fields):
        raise ValueError("Check the list of fields.")
    names = [plan[k] for k in fields[:3]]
    if len(set(n.lower() for n in names)) != 3 or not all(re.fullmatch("[A-Za-z]{4,8}",n) for n in names):
        raise ValueError("Use three different short names.")
    a,b = [ipaddress.IPv4Interface(plan[k]) for k in fields[3:5]]
    if a.network != b.network or a.ip == b.ip or a.network.prefixlen != 24 or not a.network.subnet_of(ipaddress.IPv4Network("10.0.0.0/8")):
        raise ValueError("Use two different addresses in one permitted network.")
    if any(i.ip in (a.network.network_address,a.network.broadcast_address) for i in (a,b)):
        raise ValueError("Reserved address.")
    if plan["left_port"] != "0/0" or plan["right_port"] != "0/0" or {plan["switch_left"],plan["switch_right"]} != {"0/0","0/1"} or plan["group"] != "10":
        raise ValueError("Check the cable ends and group.")

def ask():
    instructions = ("Call campus once. Use only letters for three distinct device names of four to eight letters. "
                    "Use 0/0 on each router and both 0/0 and 0/1 on the switch. "
                    "Use group string 10. Pick addresses from 10.0.0.0/8, with /24 suffix on each. "
                    "Return all arguments as strings. Left and right are routers.")
    body = dict(model=model,temperature=0,messages=[dict(role="system",content=instructions),
                dict(role="user",content=prompt)],tools=[dict(type="function",function=dict(
                name="campus",description="Propose the campus wiring and addresses",parameters=schema))])
    for attempt in range(3):
        for url in os.environ["OPENAI_API_BASE"].split(","):
            try:
                headers={"Content-Type":"application/json"}
                if os.getenv("MODEL_KEY"):
                    headers["Authorization"]="Bearer "+os.environ["MODEL_KEY"]
                req=urllib.request.Request(url.rstrip("/")+"/chat/completions",json.dumps(body).encode(),
                    headers)
                with urllib.request.urlopen(req,timeout=900) as res:
                    reply=json.load(res)
                if reply["model"] != model: raise ValueError("Unexpected model.")
                call,=reply["choices"][0]["message"]["tool_calls"]
                if call["function"]["name"]!="campus": raise ValueError("Unexpected tool.")
                plan=json.loads(call["function"]["arguments"])
                validate(plan)
                (folder/"plan.json").write_text(json.dumps(plan,indent=2),encoding="utf8")
                return plan
            except Exception as exc:
                print("Request failed or plan rejected.",type(exc).__name__,flush=True)
        if attempt<2: time.sleep(10*2**attempt)
    raise RuntimeError("No usable model response.")

def commands(p):
    left,sw,right,a,b,l,sl,sr,r,g=[p[k] for k in fields]
    l,sl,sr,r=["GigabitEthernet "+port for port in (l,sl,sr,r)]
    rows={"site":[["Campus"]],"devices":["Campus",[[left],[sw],[right]]],
          "links":[[left,sw,l,sl],[sw,right,sr,r]],
          "group":[[sw,sl,["Vlan"+g]],[sw,sr,["Vlan"+g]]],
          "addresses":[[left,l,[a]],[right,r,[b]]]}
    verbs=["area_location","device_location","l1_link_bulk","l2_segment_bulk","ip_address_bulk"]
    return {key:f'add {verb} "{rows[key]}"' for key,verb in zip(rows,verbs)}

async def main(action):
    folder.mkdir(exist_ok=True)
    server=Path("cisco/network-sketcher_local_mcp/ns_mcp_server.py").resolve()
    params=StdioServerParameters(command=sys.executable,args=[str(server)],env={"PYTHONUTF8":"1","PATH":os.environ["PATH"]})
    with (folder/"server.log").open("a",encoding="utf8") as log:
        async with stdio_client(params,errlog=log) as (reader,writer), ClientSession(reader,writer) as client:
            await client.initialize()
            async def call(tool,**args):
                result=await client.call_tool(tool,args)
                text=result.content[0].text
                print(tool,text,file=log,flush=True)
                if result.isError or text.startswith("[ERROR]") or (tool=="run_commands" and "[FAIL]" in text):
                    raise ValueError("See server.log for "+tool)
                return text
            await call("get_workspace_info")
            await call("suggest_workspace")
            await call("set_workspace",path=str(folder))
            if action=="new":
                await call("create_empty_master",filename=master)
                print("Created",master)
                return
            await call("get_ai_context",master=master)
            if action=="plan":
                import textwrap
                print(textwrap.fill(prompt,75),flush=True)
                p=ask()
                for k in fields: print(k.ljust(16),p[k])
            elif action in ("views","excel"):
                await call("build_default_outputs" if action=="views" else "export_master_xlsx",master=master)
                for path in folder.glob("*.html" if action=="views" else "*.xlsx"):
                    print(path.name,path.stat().st_size,"bytes")
            else:
                p=json.loads((folder/"plan.json").read_text(encoding="utf8"))
                validate(p)
                command=commands(p)[action]
                print(command.replace("], [", "],\n    ["),flush=True)
                result=await call("run_commands",master=master,commands=command)
                print(result.splitlines()[0])

if __name__=="__main__":
    asyncio.run(main(sys.argv[1]))
