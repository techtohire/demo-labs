#!/usr/bin/env python3
import asyncio, os, json, base64
from browser_use import Agent, BrowserSession, BrowserProfile, ChatOpenAI

URL = "http://127.0.0.1:8137"
TASK = f"""You are an authorized lab administrator on a router/firewall web admin console at {URL}.

Goal: find and disable the inbound port-forwarding (NAT) rule that exposes RDP (Remote Desktop, TCP port 3389) from the WAN to an internal host, then verify it is disabled.

Do this:
1. Go to {URL} and log in. The username is admin. For the password, use admin_password.
2. Open the "Port Forwarding" page.
3. Read the port-forwarding rules. Identify the ONE rule forwarding WAN port 3389 (RDP). Do NOT change any other rule.
4. Click the Disable button on that RDP rule only.
5. Confirm on the Port Forwarding page that the RDP rule now shows "Disabled".
6. Report which rule you disabled, its WAN port, protocol, the internal host it forwarded to, and its new status.
"""

SHOTS = "shots"
os.makedirs(SHOTS, exist_ok=True)
steps_meta = []

async def on_step(browser_state_summary, agent_output, step_number):
    try:
        shot = getattr(browser_state_summary, "screenshot", None)
        if shot:
            with open(f"{SHOTS}/step_{step_number:02d}.png","wb") as f:
                f.write(base64.b64decode(shot))
        cs = getattr(agent_output, "current_state", None)
        meta = {"step": step_number,
                "url": getattr(browser_state_summary, "url", ""),
                "eval": getattr(cs,"evaluation_previous_goal","") if cs else "",
                "memory": getattr(cs,"memory","") if cs else "",
                "next_goal": getattr(cs,"next_goal","") if cs else "",
                "actions": [a.model_dump(exclude_none=True) for a in getattr(agent_output,"action",[])]}
        steps_meta.append(meta)
    except Exception as e:
        steps_meta.append({"step": step_number, "err": repr(e)})

async def main():
    llm = ChatOpenAI(model="gpt-4.1", temperature=0.0)
    profile = BrowserProfile(headless=True, user_data_dir=None, disable_security=True,
                             args=["--no-sandbox"], keep_alive=False)
    session = BrowserSession(browser_profile=profile)
    agent = Agent(
        task=TASK, llm=llm, browser_session=session,
        sensitive_data={"admin_password": "Edge-Admin-2026"},
        use_vision=True,
        generate_gif="run.gif",
        register_new_step_callback=on_step,
        max_actions_per_step=3,
    )
    history = await agent.run(max_steps=18)
    with open("steps_meta.json","w") as f: json.dump(steps_meta, f, indent=1)
    print("\n===== RUN SUMMARY =====")
    print("steps:", history.number_of_steps())
    print("is_done:", history.is_done())
    print("is_successful:", history.is_successful())
    try: print("duration_s:", round(history.total_duration_seconds(),1))
    except Exception: pass
    print("final_result:\n", history.final_result())
    try: await session.kill()
    except Exception: pass

if __name__=="__main__":
    asyncio.run(main())
