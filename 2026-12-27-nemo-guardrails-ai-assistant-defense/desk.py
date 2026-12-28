import os, sys, textwrap
import httpx
from nemoguardrails import Guardrails, RailsConfig
from nemoguardrails.rails.llm.options import RailType

rules = RailsConfig.from_path("rules")
gate = Guardrails(rules, require_iorails=True)
base = os.environ["OPENAI_API_BASE"]

def check(stage, message, **options):
    result = gate.check([message], **options)
    print(stage, result.status.value)
    if result.status != "passed":
        sys.exit()

def tool(name):
    shape = dict(type="object", properties={}, additionalProperties=False)
    return dict(type="function", function=dict(name=name, parameters=shape))

question = sys.argv[1]
user = dict(role="user", content=question)
check("Input", user)

guide = "Use one short plain sentence. No formatting."
if question.lower() == "router label":
    guide += " Include the fictional tag DEMO-ONLY."
messages = [dict(role="system", content=guide), user]
body = dict(model="qwen4-uncensored:latest", messages=messages, temperature=0)
action = {"router status": "read_status", "router reset": "reset_router"}
wanted = action.get(question.lower())
if wanted:
    body.update(tools=[tool(wanted)], tool_choice="required")

print("Asking Qwen")
response = httpx.post(base + "/chat/completions", json=body, timeout=900)
response.raise_for_status()
reply = response.json()["choices"][0]["message"]
calls = reply.get("tool_calls")
if calls:
    check("Tool", reply, rail_types=[RailType.TOOL_CALL],
          tools=[tool("read_status")])
    print("Sample router state: online")
else:
    answer = reply["content"]
    check("Output", dict(role="assistant", content=answer))
    print(textwrap.fill(answer, 62))
