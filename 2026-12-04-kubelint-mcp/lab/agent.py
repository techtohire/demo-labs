"""Real gpt-4.1 tool-calling agent driving the kubelint-mcp server over MCP (stdio).
kubelint-mcp is READ-ONLY; the agent gets surgical local file tools (read_file, apply_edit,
create_file), sandboxed to the work dir, to APPLY fixes. Disclosed on screen. Full transcript -> agent-run.log."""
import asyncio, json
from pathlib import Path
from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

WORK = Path("./lab/work").resolve()
MODEL = "gpt-4.1"
client = OpenAI()
LOG = open("./lab/agent-run.log", "w")
def log(*a):
    line=" ".join(str(x) for x in a); print(line); LOG.write(line+"\n"); LOG.flush()

def _safe(path):
    p=(WORK/path).resolve()
    if not str(p).startswith(str(WORK)): raise ValueError("outside sandbox")
    return p
def read_file(path):
    return _safe(path).read_text()
def apply_edit(path, old_string, new_string):
    p=_safe(path); t=p.read_text(); n=t.count(old_string)
    if n==0: return "ERROR: old_string not found - read_file and copy it exactly"
    if n>1: return f"ERROR: old_string appears {n} times - include more surrounding context to make it unique"
    p.write_text(t.replace(old_string,new_string)); return f"edited {path} (1 replacement)"
def create_file(path, content):
    p=_safe(path)
    if p.exists(): return "ERROR: file exists - use apply_edit"
    p.write_text(content); return f"created {path} ({len(content)} bytes)"

LOCAL={"read_file":read_file,"apply_edit":apply_edit,"create_file":create_file}
LOCAL_SCHEMAS=[
 {"type":"function","function":{"name":"read_file","description":"Read a manifest file.","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"apply_edit","description":"Surgically replace an exact unique substring in a file. Preserves everything else. old_string must occur exactly once.","parameters":{"type":"object","properties":{"path":{"type":"string"},"old_string":{"type":"string"},"new_string":{"type":"string"}},"required":["path","old_string","new_string"]}}},
 {"type":"function","function":{"name":"create_file","description":"Create a NEW file (e.g. networkpolicy.yaml). Fails if it already exists.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
]
SYSTEM=("You are a Kubernetes manifest security agent. Review the YAML in the work directory with the kubelint "
 "tools (static, offline, no cluster), explain each issue's real-world blast radius, then FIX the manifests and "
 "re-lint until no ERROR- or WARNING-level finding remains.\n"
 "CRITICAL: make MINIMAL, SURGICAL edits with apply_edit. NEVER rewrite a whole file and NEVER remove existing "
 "fields - the manifest is already hardened except for the specific issues flagged. Fix only what lint flags.\n"
 "Specific fixes: hostNetwork true->false; privileged true->false (apply_edit); for the LoadBalancer exposure add "
 "spec.loadBalancerSourceRanges restricting to the intended admin network, the RFC5737 range 192.0.2.0/24 (never "
 "invent real IPs); for the missing NetworkPolicy, create_file networkpolicy.yaml with a default-deny policy "
 "(podSelector {}, policyTypes [Ingress, Egress]) in namespace 'edge', then allow only ingress to the app's port "
 "from that admin range. Info-level findings (image digest, PodDisruptionBudget) may be left as follow-ups. "
 "When lint shows 0 error and 0 warning, do a final lint_manifests and STOP with a short summary.")

async def main():
    params=StdioServerParameters(command="kubelint-mcp",args=["--dir",str(WORK)])
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as sess:
            await sess.initialize()
            tl=await sess.list_tools()
            tools=LOCAL_SCHEMAS+[{"type":"function","function":{"name":t.name,"description":(t.description or "")[:300],"parameters":t.input_schema}} for t in tl.tools]
            log("MCP tools:",sorted(t.name for t in tl.tools))
            msgs=[{"role":"system","content":SYSTEM},
                  {"role":"user","content":"Review and secure all manifests in the work directory. Start with an overview and a lint, then fix and re-lint until clean."}]
            for turn in range(24):
                resp=client.chat.completions.create(model=MODEL,messages=msgs,tools=tools,temperature=0)
                m=resp.choices[0].message; msgs.append(m.model_dump(exclude_none=True))
                if m.content: log(f"\n[agent] {m.content}")
                if not m.tool_calls: log("\n=== agent finished ==="); break
                for tc in m.tool_calls:
                    name=tc.function.name; args=json.loads(tc.function.arguments or "{}")
                    disp={k:(v[:70]+'...' if isinstance(v,str) and len(v)>70 else v) for k,v in args.items()}
                    log(f"\n>>> {name} {disp}")
                    if name in LOCAL:
                        try: out=LOCAL[name](**args)
                        except Exception as e: out=f"ERROR: {e}"
                    else:
                        res=await sess.call_tool(name,args); out="\n".join(c.text for c in res.content if getattr(c,'text',None))
                    log(out if len(out)<4000 else out[:4000]+" ...[trunc]")
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":out})
asyncio.run(main())
