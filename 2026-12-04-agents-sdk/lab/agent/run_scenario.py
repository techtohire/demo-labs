#!/usr/bin/env python3
"""OpenAI Agents SDK HANDOFFS - parametric NetOps change-management lab.
Three real scenarios (s1 basic / s2 realistic / s3 advanced). Synthetic data, loopback only.
Each agent carries its work IN the handoff input, so every transfer is a genuine SDK handoff."""
import asyncio, json, os, sys, time
from typing import List
from pydantic import BaseModel
from agents import Agent, Runner, RunHooks, handoff, function_tool, ModelSettings

MODEL = os.environ.get("CHANGE_MODEL", "gpt-4.1")
SC = sys.argv[1] if len(sys.argv) > 1 else "s2"

BASELINE = """! ===== BR-EDGE-1  (synthetic lab baseline, documentation addresses only) =====
hostname BR-EDGE-1
!
interface GigabitEthernet0/0
 description UPLINK-TO-CORE
 ip address 198.51.100.2 255.255.255.252
!
interface GigabitEthernet0/1
 description BRANCH-LAN
 ip address 192.0.2.1 255.255.255.0
!
ip ssh version 1
!
snmp-server community public RO
!
line vty 0 4
 transport input telnet ssh
 login local
!
end
"""

SCEN = {
 "s1": dict(
   cr="Change request CR-1001: On branch router BR-EDGE-1, disable Telnet on the VTY lines and move SSH to version 2. "
      "Maintenance window Saturday 02:00-03:00. Requested by NetOps.",
   policy=("  P1 Telnet disabled on VTY (transport input ssh only).\n"
           "  P2 SSH version 2 (ip ssh version 2).\n"),
   draft=("transport input ssh only on the VTY lines, and ip ssh version 2. Output ONLY the change commands.")),
 "s2": dict(
   cr="Change request CR-2048: Harden remote management on branch router BR-EDGE-1. "
      "Restrict SSH administrative access to the NOC subnet 203.0.113.0/28 only, disable Telnet entirely, "
      "and move SSH to version 2. Apply the restriction to the VTY lines. "
      "Maintenance window Saturday 02:00-03:00. Requested by NetOps.",
   policy=("  P1 Telnet disabled on VTY (transport input ssh only).\n"
           "  P2 SSH version 2 (ip ssh version 2).\n"
           "  P3 VTY lines reference the management ACL with 'access-class <name> in'.\n"
           "  P4 Every extended ACL MUST end with an explicit 'deny ip any any log' line so denied attempts "
           "are logged (an implicit deny is NOT acceptable).\n"),
   draft=("a named extended ACL permitting SSH (tcp/22) only from the NOC subnet, applied inbound on the VTY lines "
          "with access-class, transport input ssh only, and ip ssh version 2. Output ONLY the change commands.")),
 "s3": dict(
   cr="Change request CR-3090: Full management-plane hardening on BR-EDGE-1. Restrict SSH to the NOC subnet "
      "203.0.113.0/28 only, disable Telnet, move SSH to version 2, remove the plaintext SNMP community and "
      "replace it with SNMPv3 auth-priv, and send logs to the syslog collector at 198.51.100.34. "
      "Maintenance window Saturday 02:00-03:00. Requested by NetOps.",
   policy=("  P1 Telnet disabled on VTY (transport input ssh only).\n"
           "  P2 SSH version 2 (ip ssh version 2).\n"
           "  P3 VTY lines reference the management ACL with 'access-class <name> in'.\n"
           "  P4 Every extended ACL MUST end with an explicit 'deny ip any any log' line (implicit deny NOT acceptable).\n"
           "  P5 The plaintext 'snmp-server community' line MUST be removed and replaced with an SNMPv3 group/user (auth priv).\n"
           "  P6 A 'logging host' line for the syslog collector MUST be present.\n"),
   draft=("a named extended ACL permitting SSH only from the NOC subnet applied inbound on VTY with access-class, "
          "transport input ssh only, ip ssh version 2, removal of the plaintext snmp-server community replaced by "
          "an SNMPv3 group+user with auth priv, and a logging host for the collector. Output ONLY the change commands.")),
}[SC]

@function_tool
def get_baseline() -> str:
    """Return the current synthetic running-config baseline for BR-EDGE-1."""
    return BASELINE

class IntakeOut(BaseModel):
    cr_id: str; device: str; intent: str; requirements: List[str]; window: str
class ConfigOut(BaseModel):
    draft_commands: str; notes: str
class ReviewBack(BaseModel):
    failed_items: List[str]; feedback: str
class ReviewApproved(BaseModel):
    approved_commands: str; review_summary: str

CAP = {"intake": None, "drafts": [], "reviews": [], "approved": None}

approver = Agent(name="Approver", model=MODEL,
    handoff_description="Produces the final MOP and rollback plan once a change passes review.",
    instructions=(
        "You are the change approver. You have received a POLICY-APPROVED Cisco IOS change in the handoff "
        "input (approved_commands). Produce the final deliverable as plain text with three labelled sections:\n"
        "1) FINAL CONFIG - the exact IOS commands to apply.\n"
        "2) MOP - numbered Method of Procedure: pre-checks, ordered apply steps, and post-change verification commands.\n"
        "3) ROLLBACK - exact IOS commands that revert the change to the original baseline state.\n"
        "Be concise and literal; do not invent devices or addresses."))

config_agent = Agent(name="Config", model=MODEL, reset_tool_choice=False,
    handoff_description="Drafts or revises the Cisco IOS change, then hands off to Review.",
    model_settings=ModelSettings(tool_choice="required"),
    instructions=(
        "You are a network config engineer. The current synthetic BR-EDGE-1 baseline is:\n" + BASELINE + "\n"
        "Draft the Cisco IOS commands implementing the change: " + SCEN["draft"] + " "
        "If the handoff input contains REVIEW FEEDBACK (failed_items), revise to fix exactly those items. "
        "You transfer your work by handing off to the Review agent, placing your commands in draft_commands. "
        "Do not answer with a plain message; always transfer via the handoff."))

review_agent = Agent(name="Review", model=MODEL, reset_tool_choice=False,
    model_settings=ModelSettings(tool_choice="required"),
    handoff_description="Checks the drafted change against policy; returns to Config on failure, else forwards to Approver.",
    instructions=(
        "You are a network security reviewer. Check the drafted IOS change (draft_commands in the handoff "
        "input) against this policy, item by item:\n" + SCEN["policy"] +
        "If ANY item fails, hand off to the Config agent (ReviewBack) with failed_items + feedback. "
        "If ALL pass, hand off to the Approver agent (ReviewApproved) with approved_commands + review_summary."))

intake = Agent(name="Intake", model=MODEL, reset_tool_choice=False,
    model_settings=ModelSettings(tool_choice="required"),
    handoff_description="Parses an incoming change request into structured fields.",
    instructions=(
        "You are the change-intake agent. Parse the incoming change request into structured fields and "
        "hand off to the Config agent, placing the parsed fields in the handoff input."))

async def cap_intake(ctx, data: IntakeOut):
    CAP["intake"] = data.model_dump(); print(">>> HANDOFF Intake -> Config", flush=True)
async def cap_config(ctx, data: ConfigOut):
    CAP["drafts"].append(data.model_dump()); print(">>> HANDOFF Config -> Review", flush=True)
async def cap_back(ctx, data: ReviewBack):
    CAP["reviews"].append({"result": "SEND_BACK", **data.model_dump()}); print(">>> HANDOFF Review -> Config (send back)", flush=True)
async def cap_appr(ctx, data: ReviewApproved):
    CAP["reviews"].append({"result": "APPROVED", **data.model_dump()}); CAP["approved"] = data.model_dump(); print(">>> HANDOFF Review -> Approver", flush=True)

intake.handoffs = [handoff(config_agent, input_type=IntakeOut, on_handoff=cap_intake)]
config_agent.handoffs = [handoff(review_agent, input_type=ConfigOut, on_handoff=cap_config)]
review_agent.handoffs = [
    handoff(config_agent, input_type=ReviewBack, on_handoff=cap_back),
    handoff(approver, input_type=ReviewApproved, on_handoff=cap_appr)]

class Trace(RunHooks):
    def __init__(self): self.chain=[]
    async def on_agent_start(self, ctx, agent):
        self.chain.append(agent.name); print(f"--- agent start: {agent.name}", flush=True)

async def main():
    hooks = Trace(); t0=time.time()
    print(f"[{SC}] CHANGE REQUEST:\n"+SCEN["cr"]+"\n")
    result = await Runner.run(intake, SCEN["cr"], hooks=hooks, max_turns=24)
    dt=time.time()-t0
    usage={"requests":0,"input_tokens":0,"output_tokens":0,"total_tokens":0}
    for rr in (result.raw_responses or []):
        u=getattr(rr,"usage",None)
        if u:
            usage["requests"]+=1
            usage["input_tokens"]+=getattr(u,"input_tokens",0) or 0
            usage["output_tokens"]+=getattr(u,"output_tokens",0) or 0
            usage["total_tokens"]+=getattr(u,"total_tokens",0) or 0
    # gpt-4.1 pricing: $2.00/M input, $8.00/M output
    usage["cost_usd"]=round(usage["input_tokens"]/1e6*2.0 + usage["output_tokens"]/1e6*8.0, 4)
    out = {"scenario": SC, "agent_chain": hooks.chain, "capture": CAP,
           "final_output": result.final_output, "elapsed_s": round(dt,1), "usage": usage}
    os.makedirs(f"out_{SC}", exist_ok=True); json.dump(out, open(f"out_{SC}/run.json","w"), indent=1)
    print("\n===== AGENT CHAIN =====\n  " + "  ->  ".join(hooks.chain))
    print(f"\nwrote out_{SC}/run.json  handoffs={len(hooks.chain)-1} drafts={len(CAP['drafts'])} reviews={len(CAP['reviews'])} elapsed={dt:.1f}s  usage={usage}")

if __name__ == "__main__":
    asyncio.run(main())
