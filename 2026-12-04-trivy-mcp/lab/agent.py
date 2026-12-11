"""gpt-4.1 agent that drives aquasecurity/trivy-mcp over MCP (stdio) to triage CVEs in a
local project, bump the dependency versions, and rescan. Trivy's vuln DB is a public DB
downloaded over the network (disclosed); scans are of local files only (no Docker)."""
import asyncio, os, json, sys
from pathlib import Path
from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

WORK = Path(os.path.abspath("project"))
MODEL = "gpt-4.1"
client = OpenAI()

def _safe(path):
    p = (WORK / path).resolve() if not os.path.isabs(path) else Path(path).resolve()
    if not str(p).startswith(str(WORK)): raise ValueError("outside sandbox")
    return p
def read_file(path): return _safe(path).read_text()
def apply_edit(path, old_string, new_string):
    p=_safe(path); t=p.read_text(); n=t.count(old_string)
    if n==0: return "ERROR: old_string not found - read_file and copy it exactly"
    if n>1: return f"ERROR: old_string appears {n} times - add surrounding context to make it unique"
    p.write_text(t.replace(old_string,new_string)); return f"edited {path} (1 replacement)"
def create_file(path, content):
    p=_safe(path)
    if p.exists(): return "ERROR: file exists - use apply_edit"
    p.write_text(content); return f"created {path} ({len(content)} bytes)"
LOCAL={"read_file":read_file,"apply_edit":apply_edit,"create_file":create_file}
LOCAL_SCHEMAS=[
 {"type":"function","function":{"name":"read_file","description":"Read a file in the project (relative path).","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"apply_edit","description":"Replace an exact unique substring in a project file (e.g. bump a pinned version). old_string must occur exactly once.","parameters":{"type":"object","properties":{"path":{"type":"string"},"old_string":{"type":"string"},"new_string":{"type":"string"}},"required":["path","old_string","new_string"]}}},
 {"type":"function","function":{"name":"create_file","description":"Create a NEW file. Fails if it exists.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
]

SYSTEM=("You are a dependency-vulnerability triage agent for a small, network-facing REST API "
 "service (project 'edge-api'). Use the Trivy MCP tools to scan the LOCAL project, then remediate.\n"
 "Workflow:\n"
 "1. Call trivy_version (note the vulnerability DB version/date - it is a PUBLIC DB downloaded over "
 "the network).\n"
 "2. Call scan_filesystem on the ABSOLUTE project path with targetType='filesystem', "
 "scanType=['vuln'], outputFormat='json', severities=['CRITICAL','HIGH','MEDIUM']. Keep the batch_id.\n"
 "3. Call findings_list with that batchID to retrieve findings. PRIORITIZE by severity "
 "(CRITICAL then HIGH) AND by fix availability (a known FixedVersion). For a network-facing "
 "service, call out the ones that matter most: request/parsing bugs in the web stack "
 "(Werkzeug, Flask, Jinja2), YAML deserialization RCE (PyYAML), HTTP client header/redirect "
 "leaks and CRLF (urllib3, requests), and the JS prototype-pollution issues (lodash, minimist).\n"
 "4. FIX: for EVERY package with a CRITICAL or HIGH finding, bump its pinned version to AT LEAST "
 "the highest FixedVersion Trivy reported for that package. Use apply_edit on requirements.txt "
 "(one line per package) and on package-lock.json (bump the \"version\" of lodash and minimist; "
 "the exact resolved/integrity values do not affect the version-based scan). Make MINIMAL edits; "
 "do not rewrite whole files.\n"
 "5. Re-run scan_filesystem on the same path and compare the counts. Summarize: how many findings "
 "before vs after, that all CRITICAL/HIGH are resolved, and honestly note any residual lower-severity "
 "items as follow-ups. Then STOP.")

async def run():
    params=StdioServerParameters(command=os.environ["TRIVY"],
        args=["mcp","-t","stdio","--trivy-binary",os.environ["TRIVY"]], env=dict(os.environ))
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            mcp_tools=(await s.list_tools()).tools
            schemas=list(LOCAL_SCHEMAS)
            for t in mcp_tools:
                schemas.append({"type":"function","function":{"name":t.name,
                    "description":(t.description or "")[:900],"parameters":t.input_schema}})
            def text(res): return "\n".join(getattr(c,"text","") for c in res.content)
            msgs=[{"role":"system","content":SYSTEM},
                  {"role":"user","content":f"The project is at {WORK}. Scan it, triage the CVEs, fix the versions, and rescan."}]
            for turn in range(40):
                resp=client.chat.completions.create(model=MODEL,messages=msgs,tools=schemas,temperature=0)
                m=resp.choices[0].message
                msgs.append(m.model_dump(exclude_none=True))
                if not m.tool_calls:
                    print("\n===== AGENT FINAL =====\n"+(m.content or "")); break
                for tc in m.tool_calls:
                    name=tc.function.name; args=json.loads(tc.function.arguments or "{}")
                    if name in LOCAL:
                        out=LOCAL[name](**args)
                    else:
                        res=await s.call_tool(name,args); out=text(res)
                    short=out if len(out)<500 else out[:500]+f" ...[+{len(out)-500} chars]"
                    print(f"\n[tool] {name}({json.dumps(args)[:140]})\n{short}",flush=True)
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":out})
asyncio.run(run())
