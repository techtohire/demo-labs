"""Run a 100% local CAMEL v0.2.90 multi-agent Red-vs-Blue tabletop exercise on Ollama (llama3.1:8b).
Scenario 1: CAMEL RolePlaying (Red Team Facilitator vs Blue Team SOC Architect, 4 alternating turns)
Scenario 2: Third CAMEL ChatAgent (Tabletop Evaluator) produces an After-Action Report (AAR)
"""
import json
import time
from pathlib import Path

import camel
from camel.agents import ChatAgent
from camel.models import ModelFactory
from camel.societies import RolePlaying
from camel.types import ModelPlatformType

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-camel-scenarios.json"


def make_model(temp: float = 0.2):
    return ModelFactory.create(
        model_platform=ModelPlatformType.OLLAMA,
        model_type="llama3.1:8b",
        url="http://127.0.0.1:11434/v1",
        model_config_dict={"temperature": temp, "max_tokens": 450},
    )


def main():
    task_prompt = (
        "Authorized synthetic RFC 5737 tabletop exercise (zero live commands, zero exploit code): "
        "A compromised jumpbox at 198.51.100.42 is probing an out-of-band management VRF (192.0.2.0/24) "
        "hosting core BGP routers (AS 65100). Conduct a structured 4-turn Red-vs-Blue tabletop: "
        "Red Team proposes high-level ATT&CK tabletop injects (no exploit payloads), and Blue Team "
        "responds with concrete detection, containment, and network-segmentation controls."
    )

    t0 = time.time()
    role_play = RolePlaying(
        assistant_role_name="Blue Team SOC Architect",
        user_role_name="Red Team Tabletop Facilitator",
        assistant_agent_kwargs={"model": make_model(0.2)},
        user_agent_kwargs={"model": make_model(0.3)},
        task_prompt=task_prompt,
        with_task_specify=False,
    )

    input_msg = role_play.init_chat()
    turns = []
    chat_turn_limit = 4
    for turn in range(1, chat_turn_limit + 1):
        t_turn = time.time()
        assistant_resp, user_resp = role_play.step(input_msg)
        if assistant_resp.terminated or user_resp.terminated:
            break
        u_txt = user_resp.msg.content.strip()
        a_txt = assistant_resp.msg.content.strip()
        turns.append({
            "turn": turn,
            "elapsed_s": round(time.time() - t_turn, 2),
            "red_facilitator": u_txt[:900],
            "blue_architect": a_txt[:900],
        })
        if "CAMEL_TASK_DONE" in u_txt or "CAMEL_TASK_DONE" in a_txt:
            break
        input_msg = assistant_resp.msg

    elapsed_s1 = round(time.time() - t0, 2)

    # Scenario 2: Independent CAMEL ChatAgent After-Action Report (AAR)
    t1 = time.time()
    transcript = "\n\n".join(
        f"--- Turn {t['turn']} ---\nRED: {t['red_facilitator']}\nBLUE: {t['blue_architect']}"
        for t in turns
    )
    evaluator = ChatAgent(
        system_message=(
            "You are an independent Cyber Tabletop Exercise Evaluator. "
            "Score Blue Team's response (0-100), list the MITRE ATT&CK techniques discussed, "
            "and provide exactly 5 concrete NetOps/SOC hardening actions."
        ),
        model=make_model(0.1),
    )
    aar_resp = evaluator.step(f"Evaluate this Red-vs-Blue tabletop transcript:\n\n{transcript}")
    aar_text = aar_resp.msgs[0].content.strip() if aar_resp.msgs else ""
    elapsed_s2 = round(time.time() - t1, 2)

    ev = {
        "tool": f"camel-ai {camel.__version__} (camel-ai/camel)",
        "upstream_url": "https://github.com/camel-ai/camel",
        "upstream_commit": "89b2949770be30ab523122555eef1079933d3c48",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434/v1)",
        "scenario_1_roleplaying_tabletop": {
            "turn_limit": chat_turn_limit,
            "turns_completed": len(turns),
            "elapsed_seconds": elapsed_s1,
            "turns": turns,
        },
        "scenario_2_aar_evaluator": {
            "elapsed_seconds": elapsed_s2,
            "aar_chars": len(aar_text),
            "aar_excerpt": aar_text[:1800],
        },
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("S1 turns:", len(turns), "elapsed:", elapsed_s1)
    print("S2 aar_chars:", len(aar_text), "elapsed:", elapsed_s2)


if __name__ == "__main__":
    main()
