import asyncio, json, os, shutil, sys
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from openai import OpenAI

URL="http://127.0.0.1:8080/mcp"
ACTIVE="./lab/lab/active/edge-rtr1.yaml"
POST="./lab/lab/mock_post/edge-rtr1.yaml"
PRE ="./lab/lab/mock_pre/edge-rtr1.yaml"
client=OpenAI()

SYS="""You are a network change-validation assistant working through the pyATS/Genie MCP server, read-only, against a simulated IOS-XE lab router (Unicon mock_device_cli, RFC5737 addresses). 

Task: validate an approved maintenance-window change on device edge-rtr1 using a pre/post snapshot of the BGP feature.
Do EXACTLY these steps, one tool call per turn, and narrate briefly before each:
1. pyats_list_devices  (confirm the lab device).
2. pyats_learn_feature device_name="edge-rtr1" feature="bgp" snapshot_label="before".
3. lab_apply_maintenance_change  (apply the approved change in the lab).
4. pyats_learn_feature device_name="edge-rtr1" feature="bgp" snapshot_label="after".
5. pyats_diff_learned_snapshots device_name="edge-rtr1" feature="bgp" label_a="before" label_b="after".
6. Then STOP calling tools and write a short plain-English verdict: state whether the change was clean, name any UNINTENDED change the Genie diff revealed (be specific: which BGP neighbor and how its state changed), explain the likely operational impact, and recommend a next action. Base every claim only on the real tool output you saw.
"""

def oai_tools(mtools):
    out=[]
    for t in mtools:
        sch=getattr(t,"input_schema",None) or getattr(t,"inputSchema",None) or {"type":"object","properties":{}}
        out.append({"type":"function","function":{"name":t.name,"description":(t.description or "")[:900],"parameters":sch}})
    # local lab tool
    out.append({"type":"function","function":{"name":"lab_apply_maintenance_change","description":"Lab harness: apply the approved maintenance-window change on edge-rtr1 by transitioning the simulated device from its pre-change state to its post-change state. Returns confirmation.","parameters":{"type":"object","properties":{}}}})
    return out

async def main():
    transcript=[]
    def show(s):
        print(s); transcript.append(s)
    async with streamable_http_client(URL) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            mtools=(await s.list_tools()).tools
            # restrict to the handful we need to keep the schema small & focused
            keep={"pyats_list_devices","pyats_learn_feature","pyats_diff_learned_snapshots"}
            mtools=[t for t in mtools if t.name in keep]
            tools=oai_tools(mtools)
            msgs=[{"role":"system","content":SYS},
                  {"role":"user","content":"Validate the approved maintenance change on edge-rtr1. Begin."}]
            for step in range(12):
                resp=client.chat.completions.create(model="gpt-4.1",messages=msgs,tools=tools,temperature=0)
                m=resp.choices[0].message
                if m.content and m.content.strip():
                    show("\n[assistant] "+m.content.strip())
                if not m.tool_calls:
                    break
                msgs.append({"role":"assistant","content":m.content or "","tool_calls":[tc.model_dump() for tc in m.tool_calls]})
                for tc in m.tool_calls:
                    name=tc.function.name; args=json.loads(tc.function.arguments or "{}")
                    show("\n>>> tool: %s %s"%(name, json.dumps(args) if args else ""))
                    if name=="lab_apply_maintenance_change":
                        shutil.copy(POST,ACTIVE)
                        result=json.dumps({"status":"applied","device":"edge-rtr1","note":"maintenance-window change committed; device now in post-change state"})
                    else:
                        res=await s.call_tool(name,args)
                        result="".join(c.text for c in res.content if getattr(c,"text",None))
                    # trim very long tool output for the transcript/LLM
                    disp=result if len(result)<4000 else result[:4000]+"\n...(truncated)"
                    show(disp)
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":result})
    open("./lab/lab/agentrun.txt","w").write("\n".join(transcript))
    print("\n=== wrote agentrun.txt ===")

asyncio.run(main())
