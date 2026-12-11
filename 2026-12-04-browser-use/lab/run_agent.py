#!/usr/bin/env python3
import asyncio, os, sys
from browser_use import Agent, Browser, ChatOpenAI

URL = "http://127.0.0.1:8137"
TASK = f"""You are an authorized lab administrator working on a router/firewall web admin console at {URL}.

Goal: find and disable the inbound port-forwarding (NAT) rule that exposes RDP (Remote Desktop, TCP port 3389) from the WAN to an internal host, then verify it is disabled.

Steps:
1. Open {URL} and log in. Username is "admin". The password is "Edge-Admin-2026".
2. Go to the "Port Forwarding" page.
3. Read the port-forwarding rules. Identify the ONE rule that forwards WAN port 3389 (RDP). Do not touch any other rule.
4. Click the Disable button on that RDP rule only.
5. Reload/observe the Port Forwarding page and confirm the RDP rule now shows "Disabled".
6. Report: which rule you disabled, its WAN port, protocol, and where it forwarded to, and confirm its new status.
"""

async def main():
    llm = ChatOpenAI(model="gpt-4.1", temperature=0.0)
    browser = Browser('chromium', headless=True, block_ip_addresses=False)
    agent = Agent(
        task=TASK,
        llm=llm,
        browser=browser,
    )
    history = await agent.run(max_steps=25)
    print("\n===== RUN SUMMARY =====")
    print("steps:", history.number_of_steps())
    print("is_done:", history.is_done())
    print("is_successful:", history.is_successful())
    print("duration_s:", round(history.total_duration_seconds(),1))
    print("final_result:\n", history.final_result())
    try:
        await browser.stop()
    except Exception:
        pass

if __name__=="__main__":
    asyncio.run(main())
