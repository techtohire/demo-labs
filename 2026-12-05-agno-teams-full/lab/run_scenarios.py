"""Row 33: Agno Teams (agno 3.3.0) Multi-Agent Network Config Audit Lab.

Runs a real 3-member Agno Team (BGPAuditor, ACLAuditor, OpsHardeningAuditor) coordinated
by a Team Leader on local Ollama (llama3.1:8b via OpenAIChat):
  - Scenario 1 (Vulnerable Edge Router Config): Cisco IOS-style config with Telnet on VTY,
    SNMPv2c `public` RO, `permit ip any any` on EDGE-IN, and unauthenticated eBGP with no
    max-prefix -> Team delegates to specialists and flags all 4 defects with remediation CLI.
  - Scenario 2 (Hardened Edge Router Config): SSHv2-only VTY, SNMPv3 authPriv, scoped
    TCP/179 EDGE-IN + explicit deny, TCP-AO + max-prefix 50 -> Team verifies PASS/CLEAN.
"""
import json
import pathlib
import time

import agno
from agno.agent import Agent
from agno.models.openai import OpenAIChat
from agno.team import Team

OUT_PATH = pathlib.Path("/mnt/c/Users/superuser/ag-lab/remakes/agno-teams/evidence/01-agno-teams-scenarios.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def make_model() -> OpenAIChat:
    return OpenAIChat(
        id="llama3.1:8b",
        api_key="ollama",
        base_url="http://127.0.0.1:11434/v1",
        temperature=0.1,
        max_tokens=450,
    )


def build_team() -> Team:
    model = make_model()

    bgp_auditor = Agent(
        name="BGPAuditor",
        role="Audit BGP peering security (peer authentication MD5/TCP-AO and maximum-prefix limits)",
        model=model,
        instructions=[
            "Inspect ONLY the `router bgp` section of the Cisco IOS config.",
            "Check two controls: (1) TCP-AO or MD5 neighbor authentication, (2) neighbor maximum-prefix limit.",
            "Report PASS or FAIL for each control with the exact config evidence in 3-4 bullets.",
        ],
    )

    acl_auditor = Agent(
        name="ACLAuditor",
        role="Audit edge ingress ACLs for overly permissive wildcard rules",
        model=model,
        instructions=[
            "Inspect ONLY the `ip access-list extended` section of the Cisco IOS config.",
            "Flag any `permit ip any any` rule as CRITICAL FAIL; verify scoped TCP/179 + explicit deny as PASS.",
            "Report PASS or FAIL concisely in 3-4 bullets.",
        ],
    )

    mgmt_auditor = Agent(
        name="MgmtHardeningAuditor",
        role="Audit management-plane hardening (VTY transport SSHv2 vs Telnet, SNMPv3 vs SNMPv2c)",
        model=model,
        instructions=[
            "Inspect ONLY `line vty` and `snmp-server` lines of the Cisco IOS config.",
            "Flag `transport input telnet` or `snmp-server community public` as FAIL; SSHv2-only + SNMPv3 authPriv as PASS.",
            "Report PASS or FAIL concisely in 3-4 bullets.",
        ],
    )

    return Team(
        name="NetOpsConfigAuditTeam",
        model=model,
        members=[bgp_auditor, acl_auditor, mgmt_auditor],
        delegate_to_all_members=True,
        show_members_responses=True,
        store_member_responses=True,
        instructions=[
            "You are the NetOps Config Audit Team Leader.",
            "Synthesize the findings from BGPAuditor, ACLAuditor, and MgmtHardeningAuditor.",
            "End with an explicit line: `OVERALL_VERDICT: FAIL` if any control failed, or `OVERALL_VERDICT: PASS` if all controls passed.",
            "When FAIL, provide exact Cisco IOS remediation commands.",
        ],
    )


VULN_CONFIG = """hostname edge-rtr-01
!
snmp-server community public RO
!
ip access-list extended EDGE-IN
 permit tcp 198.51.100.0 0.0.0.255 any eq 179
 permit ip any any
!
router bgp 65100
 bgp log-neighbor-changes
 neighbor 198.51.100.2 remote-as 65200
!
line vty 0 4
 transport input telnet ssh
 login local
end"""

HARDENED_CONFIG = """hostname edge-rtr-01
!
snmp-server group NETOPS_V3 v3 priv
snmp-server user netops_mon NETOPS_V3 v3 auth sha256 REDACTED priv aes 256 REDACTED
!
ip access-list extended EDGE-IN
 permit tcp 198.51.100.2 0.0.0.0 any eq 179
 deny ip any any log
!
router bgp 65100
 bgp log-neighbor-changes
 neighbor 198.51.100.2 remote-as 65200
 neighbor 198.51.100.2 ao BGP_KEYCHAIN
 neighbor 198.51.100.2 maximum-prefix 50 80 restart 5
!
line vty 0 4
 transport input ssh
 login local
end"""


def run_scenario(name: str, cfg: str) -> dict:
    team = build_team()
    prompt = f"Audit this synthetic Cisco IOS edge router configuration:\n\n```\n{cfg}\n```"
    t0 = time.perf_counter()
    resp = team.run(prompt)
    elapsed = round(time.perf_counter() - t0, 2)

    content = str(getattr(resp, "content", "") or "")
    member_outputs = []
    for m in getattr(resp, "member_responses", None) or []:
        member_outputs.append({
            "agent_name": getattr(m, "agent_name", getattr(m, "name", "member")),
            "content": str(getattr(m, "content", ""))[:900],
        })

    verdict = "UNKNOWN"
    if "OVERALL_VERDICT: FAIL" in content:
        verdict = "FAIL"
    elif "OVERALL_VERDICT: PASS" in content:
        verdict = "PASS"

    return {
        "scenario": name,
        "elapsed_seconds": elapsed,
        "member_response_count": len(member_outputs),
        "verdict": verdict,
        "member_responses": member_outputs,
        "leader_synthesis": content[:2200],
    }


def main() -> None:
    s1 = run_scenario("vulnerable_ios_edge_config", VULN_CONFIG)
    s2 = run_scenario("hardened_ios_edge_config", HARDENED_CONFIG)

    evidence = {
        "tool": f"Agno Teams (agno {agno.__version__})",
        "upstream_url": "https://github.com/agno-agi/agno",
        "upstream_commit": "f7425ab03e2ab41f0f4384e93df7022283f48b27",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434/v1)",
        "pattern": "Team(delegate_to_all_members=True) -> [BGPAuditor, ACLAuditor, MgmtHardeningAuditor]",
        "scenario_1_vulnerable_config": s1,
        "scenario_2_hardened_config": s2,
        "summary_checks": {
            "vuln_failed_as_expected": s1["verdict"] == "FAIL",
            "hardened_passed_as_expected": s2["verdict"] == "PASS",
            "all_3_members_ran_s1": s1["member_response_count"] == 3,
            "all_3_members_ran_s2": s2["member_response_count"] == 3,
        },
    }
    OUT_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence["summary_checks"], indent=2))
    print(f"S1: verdict={s1['verdict']} ({s1['member_response_count']} members, {s1['elapsed_seconds']}s)")
    print(f"S2: verdict={s2['verdict']} ({s2['member_response_count']} members, {s2['elapsed_seconds']}s)")


if __name__ == "__main__":
    main()
