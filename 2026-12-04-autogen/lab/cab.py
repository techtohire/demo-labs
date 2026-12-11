"""Change Advisory Board as an AutoGen (microsoft/autogen) Swarm: four specialized
agents hand off to each other to review a NetOps change. planner -> risk_reviewer
-> (REJECT -> planner -> ... ) -> implementer -> auditor. The auditor uses a tool to
APPLY the approved config to simulated loopback switches and read back a compliance
check. Real gpt-4o agents + real handoffs; devices & configs are synthetic (RFC5737)."""
import asyncio, os, socket, json, sys
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.teams import Swarm
from autogen_agentchat.conditions import TextMentionTermination, MaxMessageTermination
from autogen_agentchat.messages import HandoffMessage, ToolCallExecutionEvent, ToolCallRequestEvent
from autogen_ext.models.openai import OpenAIChatCompletionClient

PORT = int(os.getenv("DEVSIM_PORT", "9191"))
LOG = open(os.path.join(os.path.dirname(__file__), "..", "out", "cab_run.log"), "w")
def emit(s=""):
    print(s); LOG.write(s + "\n"); LOG.flush(); sys.stdout.flush()

def apply_and_verify(device: str, config: str) -> str:
    """Apply an IOS config block to a simulated lab switch (core-sw-1 or core-sw-2) over
    the loopback management network and return show output plus a policy compliance check.
    Args:
        device: the device name, 'core-sw-1' or 'core-sw-2'.
        config: the full IOS configuration block to apply.
    """
    s = socket.socket(); s.connect(("127.0.0.1", PORT))
    s.sendall((f"APPLY {device}\n{config}\n---END---").encode()); s.shutdown(socket.SHUT_WR)
    data = b""
    while True:
        c = s.recv(4096)
        if not c: break
        data += c
    s.close()
    return data.decode()

POLICY = """CAB CHANGE POLICY (enforce ALL rules):
1. No overly-broad permits such as 'permit ip any any'.
2. The guest VLAN must be EXPLICITLY denied to BOTH the management subnet 198.51.100.0/24
   AND the data subnet 192.0.2.0/24, and those deny lines MUST include the 'log' keyword.
3. The new VLAN ID must be in the approved range 50-79 and must not collide with existing
   VLANs (10 DATA, 20 VOICE, 99 MGMT).
4. The change MUST include a rollback plan.
5. The guest ACL must be applied INBOUND (ip access-group ... in) on the guest interface."""

INTENT = """CHANGE REQUEST CR-2048: Onboard a new guest-WiFi VLAN on core-sw-1 and core-sw-2.
Guests need internet access but must be kept off our internal networks. Pick an appropriate
VLAN ID, assign the guest SVI 203.0.113.1/24, and apply an access control list. This is a
synthetic lab change on simulated loopback devices."""

def client():
    return OpenAIChatCompletionClient(model="gpt-4o", temperature=0.3)

planner = AssistantAgent("planner", client(), handoffs=["risk_reviewer"],
    system_message=("You are the PLANNER on a Change Advisory Board. Draft a concrete change plan "
     "for the requested NetOps change: which VLAN ID, the guest SVI, and the access-list rules "
     "(as IOS-style lines). Keep it a first-pass plan based on good practice. If the risk_reviewer "
     "hands the plan back as REJECTED, carefully revise it to fix EVERY reason they listed, then "
     "hand back to the risk_reviewer. Always hand off to risk_reviewer when your draft is ready. "
     "Do not generate final device configs yourself."))

risk_reviewer = AssistantAgent("risk_reviewer", client(), handoffs=["planner", "implementer"],
    system_message=("You are the RISK REVIEWER on a Change Advisory Board. Check the planner's plan "
     "against this policy, rule by rule:\n" + POLICY + "\n"
     "If ANY rule is not clearly satisfied, reply starting with 'REJECTED' and a numbered list of the "
     "specific unmet rules, then hand off to planner. Only when EVERY rule is satisfied, reply starting "
     "with 'APPROVED' and a one-line rationale, then hand off to implementer. Be strict and specific."))

implementer = AssistantAgent("implementer", client(), handoffs=["auditor"],
    system_message=("You are the IMPLEMENTER on a Change Advisory Board. Take the APPROVED plan and "
     "produce the exact IOS configuration block for BOTH core-sw-1 and core-sw-2 (identical), using "
     "'ip access-list extended', permit/deny lines, 'interface Vlan<id>', 'ip address', and "
     "'ip access-group <name> in'. Build the ACL STRICTLY from the approved plan: the deny lines to the "
     "management (198.51.100.0/24) and data (192.0.2.0/24) subnets WITH 'log', then end with a permit "
     "SCOPED TO THE GUEST SUBNET for internet-bound traffic (e.g. 'permit ip 203.0.113.0 0.0.0.255 any'). "
     "NEVER use 'permit ip any any'. Also write a short ROLLBACK PLAN (the 'no' commands to revert). "
     "Present the config clearly, then hand off to auditor."))

auditor = AssistantAgent("auditor", client(), tools=[apply_and_verify], reflect_on_tool_use=True,
    system_message=("You are the AUDITOR on a Change Advisory Board. For EACH device (core-sw-1 and "
     "core-sw-2), call apply_and_verify with the implementer's exact config block to apply it to the "
     "simulated loopback switch and get a compliance check. Examine compliance_ok and each check. Write "
     "a final verdict: whether the change is compliant and safe to deploy, citing the show output and "
     "any failed checks. End your message with the exact line: AUDIT COMPLETE."))

async def main():
    emit("=" * 80)
    emit("CHANGE ADVISORY BOARD  |  framework: AutoGen (microsoft/autogen) Swarm  |  agents: gpt-4o")
    emit("DISCLOSED LAB: simulated loopback switches (core-sw-1/2), synthetic configs, RFC5737 addressing.")
    emit("Handoffs: planner -> risk_reviewer -> [reject -> planner ...] -> implementer -> auditor")
    emit("=" * 80 + "\n")
    team = Swarm(participants=[planner, risk_reviewer, implementer, auditor],
                 termination_condition=TextMentionTermination("AUDIT COMPLETE") | MaxMessageTermination(40))
    last = None
    async for msg in team.run_stream(task=INTENT):
        src = getattr(msg, "source", None)
        if isinstance(msg, HandoffMessage):
            emit(f"    >>> HANDOFF: {msg.source} -> {msg.target}")
            continue
        if isinstance(msg, ToolCallRequestEvent):
            for fc in msg.content:
                if fc.name == "apply_and_verify":
                    try: dev = json.loads(fc.arguments).get("device", "?")
                    except Exception: dev = "?"
                    emit(f"    [auditor -> loopback] apply_and_verify(device={dev})")
            continue
        if isinstance(msg, ToolCallExecutionEvent):
            for r in msg.content:
                try:
                    d = json.loads(r.content)
                    if "compliance_ok" in d:
                        emit(f"    [loopback {d.get('device','?')}] applied; compliance_ok={d.get('compliance_ok')}  "
                             f"({sum(1 for c in d.get('compliance_checks',[]) if c['pass'])}/"
                             f"{len(d.get('compliance_checks',[]))} checks pass)")
                except Exception:
                    pass
            continue
        content = getattr(msg, "content", None)
        if src and isinstance(content, str) and src != "user":
            emit(f"\n#### {src.upper()} ####")
            for line in content.splitlines():
                emit("  " + line)
            last = src
    emit("\n[done] CAB run complete.")
    LOG.close()
    await planner._model_client.close()

asyncio.run(main())
