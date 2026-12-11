#!/usr/bin/env python3
"""A red-vs-blue TABLETOP exercise driven by CAMEL multi-agent ChatAgents (gpt-4.1).
FICTIONAL lab network (RFC5737 docs ranges). Conceptual + defensive only: the Red agent names
attacker moves mapped to MITRE ATT&CK at the concept level with NO exploit code; Blue responds
with detections + containment using ONLY the control/log inventory; an Umpire scores visibility.
Output: a gap report. All model output is real and captured."""
import json, os, re, sys
from pathlib import Path
from camel.agents import ChatAgent
from camel.models import ModelFactory
from camel.types import ModelPlatformType

NET = json.loads(Path(os.environ["NETFILE"]).read_text())
ROUNDS = int(os.environ.get("ROUNDS", "5"))

def model():
    return ModelFactory.create(model_platform=ModelPlatformType.OPENAI, model_type="gpt-4.1",
                               model_config_dict={"temperature": 0})

topo = {k: NET[k] for k in ("company", "subnets", "assets")}
blue_inv = {"log_sources": NET["log_sources"], "controls": NET["controls"]}
full_inv = {**blue_inv, "known_gaps": NET["known_gaps_not_shared_with_blue"]}

RED_SYS = (
 "You are RED, a cyber tabletop exercise lead running a CONCEPTUAL, defensive-training scenario on a "
 "FICTIONAL company network. Each round you propose ONE realistic attacker action that advances an "
 "intrusion, described at the CONCEPTUAL level ONLY. Absolutely NO exploit code, commands, payloads, or "
 "step-by-step how-to - this is a planning tabletop, not an attack. For each move give: a short name, the "
 "intrusion phase, the MITRE ATT&CK technique id + name, the target asset(s) from the topology, and 2-3 "
 "sentences on what the adversary would attempt and what artifacts it might leave. Build a coherent kill "
 "chain across rounds (initial access -> execution -> discovery -> lateral movement -> exfiltration). "
 "End every move with a line exactly like: TECHNIQUE: T1059.001 PowerShell\n\nTopology:\n" + json.dumps(topo, indent=1))

BLUE_SYS = (
 "You are BLUE, the defender in a conceptual tabletop on a fictional network. Given RED's proposed move, "
 "respond with: (1) DETECTION - which of YOUR log sources (if any) would show it and a short Sigma-style "
 "rule IDEA (logsource + a plain-English condition, NOT full code); (2) CONTAINMENT - a response using ONLY "
 "controls you actually have. Be honest: if you have no log source or control that covers it, say 'NO VISIBILITY' "
 "and explain the blind spot. Do not invent tools you do not have.\n\nYour inventory (this is ALL you have):\n"
 + json.dumps(blue_inv, indent=1))

UMP_SYS = (
 "You are the UMPIRE of a conceptual red-vs-blue tabletop on a fictional network. Given RED's move and BLUE's "
 "response, score BLUE's VISIBILITY honestly against the TRUE inventory (including known gaps BLUE cannot see). "
 "Output exactly three lines:\n"
 "VERDICT: DETECTED | PARTIAL | BLIND\n"
 "TECHNIQUE: <Txxxx name from Red's move>\n"
 "WHY: <one sentence on whether the log sources/controls actually give visibility>\n\n"
 "True inventory incl. gaps:\n" + json.dumps(full_inv, indent=1))

def content(resp):
    return resp.msgs[0].content.strip()

def main():
    red = ChatAgent(system_message=RED_SYS, model=model())
    blue = ChatAgent(system_message=BLUE_SYS, model=model())
    ump = ChatAgent(system_message=UMP_SYS, model=model())
    rounds = []
    history = ""
    for n in range(1, ROUNDS + 1):
        print(f"\n{'='*70}\nROUND {n}\n{'='*70}")
        rmsg = red.step(f"Round {n}. Prior rounds so far:\n{history or '(none)'}\nPropose the single next attacker move.")
        rtext = content(rmsg)
        print(f"\n--- RED ---\n{rtext}")
        bmsg = blue.step(f"RED's round {n} move:\n{rtext}\n\nGive your detection + containment.")
        btext = content(bmsg)
        print(f"\n--- BLUE ---\n{btext}")
        umsg = ump.step(f"RED move:\n{rtext}\n\nBLUE response:\n{btext}\n\nScore this round.")
        utext = content(umsg)
        print(f"\n--- UMPIRE ---\n{utext}")
        verdict = (re.search(r"VERDICT:\s*(DETECTED|PARTIAL|BLIND)", utext) or [None, "?"])[1]
        tech = (re.search(r"TECHNIQUE:\s*(.+)", utext) or [None, "?"]).__getitem__(1).strip()
        rounds.append({"round": n, "technique": tech, "verdict": verdict})
        history += f"\nRound {n}: {tech} -> {verdict}"
    print(f"\n{'='*70}\nSCOREBOARD\n{'='*70}")
    for r in rounds:
        print(f"  Round {r['round']}: {r['technique']:<34} {r['verdict']}")
    # Gap report from the umpire, grounded in the real round results
    gap = ump.step(
        "The exercise is over. Using the rounds you scored, write the GAP REPORT:\n"
        "1) UNDETECTED TECHNIQUES: list each BLIND/PARTIAL round with its ATT&CK id+name.\n"
        "2) RECOMMENDED ADDITIONS: the specific log sources / controls to add to close each gap "
        "(e.g. Sysmon + PowerShell logging, DNS query logging, endpoint EDR, egress web proxy, east-west NetFlow), "
        "each tied to the technique(s) it would have caught.\n"
        "Keep it concise and defensive. No attacker how-to.")
    print(f"\n{'='*70}\nGAP REPORT\n{'='*70}\n{content(gap)}")
    Path("out").mkdir(exist_ok=True)
    Path("out/rounds.json").write_text(json.dumps(rounds, indent=1))

if __name__ == "__main__":
    main()
