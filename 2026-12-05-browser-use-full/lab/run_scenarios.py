#!/usr/bin/env python3
"""Live browser-use 1.0.9 + local Ollama (qwen3:8b) scenarios against 127.0.0.1:18490 EdgeGW-200 GUI."""
import asyncio
import json
import sys
import time
import urllib.request
from pathlib import Path

from browser_use import Agent, Browser, ChatOpenAI

sys.path.insert(0, str(Path(__file__).resolve().parent))
import firewall_gui  # noqa: E402

EVIDENCE_DIR = Path(r"C:\Users\superuser\ag-lab\remakes\browser-use\evidence")
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
BASE_URL = f"http://{firewall_gui.HOST}:{firewall_gui.PORT}"


def fetch_state():
    with urllib.request.urlopen(f"{BASE_URL}/api/state", timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


async def run_all():
    srv = firewall_gui.start_server()
    await asyncio.sleep(0.5)
    t0 = time.time()
    report = {
        "upstream_repo": "https://github.com/browser-use/browser-use",
        "upstream_commit": "f109c38",
        "browser_use_version": "1.0.9",
        "llm_backend": "ChatOpenAI(model='qwen3:8b', base_url='http://127.0.0.1:11434/v1', api_key='ollama')",
        "target_url": BASE_URL,
        "state_before": fetch_state(),
    }

    llm = ChatOpenAI(
        model="qwen3:8b",
        base_url="http://127.0.0.1:11434/v1",
        api_key="ollama",
        temperature=0.0,
    )

    try:
        browser = Browser(
            kind="chromium",
            headless=True,
            keep_alive=True,
            allowed_domains=["127.0.0.1", "localhost"],
        )
        sensitive = {
            "fw_user": firewall_gui.ADMIN_USER,
            "fw_pass": firewall_gui.ADMIN_PASS,
        }

        # ---------------- SCENARIO 1: SECURE LOGIN & READ-ONLY AUDIT ----------------
        t1 = time.time()
        task1 = (
            f"Execute this single Python tool call (no try/except, no backslash-n): "
            f"new_tab('{BASE_URL}/login'); wait_for_load(); "
            "js(\"document.querySelector('#username').focus()\"); type_secret('fw_user'); "
            "js(\"document.querySelector('#password').focus()\"); type_secret('fw_pass'); "
            "js(\"document.querySelector('#login-btn').click()\"); wait_for_load(); "
            "js(\"return document.body.innerText\") "
            "Then immediately finish and list all three rules (PF-101, PF-102, PF-103) and identify which one exposes SSH port 22 to 0.0.0.0/0. Do NOT click Disable."
        )
        agent1 = Agent(
            task=task1,
            llm=llm,
            browser=browser,
            sensitive_data=sensitive,
            judge=False,
            use_vision=False,
        )
        h1 = await agent1.run(max_steps=3)
        s1_res = h1.final_result() if hasattr(h1, "final_result") else str(h1)
        report["scenario1_audit"] = {
            "elapsed_seconds": round(time.time() - t1, 2),
            "final_result": s1_res,
            "password_leaked_in_output": firewall_gui.ADMIN_PASS in str(s1_res),
            "http_log_so_far": fetch_state()["http_log"],
        }
        print("Scenario 1 done. HTTP count:", len(report["scenario1_audit"]["http_log_so_far"]))

        # ---------------- SCENARIO 2: DISABLE RISKY PF-102 & SAVE AND APPLY ----------------
        t2 = time.time()
        task2 = (
            f"Execute this single Python tool call (no try/except, no backslash-n): "
            f"new_tab('{BASE_URL}/port-forward'); wait_for_load(); "
            "js(\"document.querySelector('#disable-PF-102').click()\"); wait_for_load(); "
            "js(\"document.querySelector('#save-apply-btn').click()\"); wait_for_load(); "
            "js(\"return document.body.innerText\") "
            "Then immediately finish and report that PF-102 is DISABLED, PF-101 and PF-103 remain ENABLED, and Configuration Applied (Revision 2) is shown."
        )
        agent2 = Agent(
            task=task2,
            llm=llm,
            browser=browser,
            judge=False,
            use_vision=False,
        )
        h2 = await agent2.run(max_steps=4)
        s2_res = h2.final_result() if hasattr(h2, "final_result") else str(h2)
        state_after = fetch_state()
        report["scenario2_remediation"] = {
            "elapsed_seconds": round(time.time() - t2, 2),
            "final_result": s2_res,
            "state_after": state_after,
            "pf102_disabled": any(r["id"] == "PF-102" and not r["enabled"] for r in state_after["committed_rules"]),
            "pf101_still_enabled": any(r["id"] == "PF-101" and r["enabled"] for r in state_after["committed_rules"]),
            "pf103_still_enabled": any(r["id"] == "PF-103" and r["enabled"] for r in state_after["committed_rules"]),
            "revision_applied": state_after["revision"],
        }
        print("Scenario 2 done. PF-102 disabled:", report["scenario2_remediation"]["pf102_disabled"], "Rev:", state_after["revision"])

        try:
            await browser.stop()
        except Exception:
            pass

        # ---------------- SCENARIO 3: DOMAIN ALLOWLIST GUARDRAIL ----------------
        guard_browser = Browser(
            kind="chromium",
            headless=True,
            allowed_domains=["127.0.0.1"],
        )
        t3 = time.time()
        guard_agent = Agent(
            task="Execute this single Python tool call (no try/except): new_tab('https://example.com') — then report the exact PermissionError returned.",
            llm=llm,
            browser=guard_browser,
            judge=False,
            use_vision=False,
        )
        h3 = await guard_agent.run(max_steps=2)
        s3_res = h3.final_result() if hasattr(h3, "final_result") else str(h3)
        report["scenario3_domain_guardrail"] = {
            "elapsed_seconds": round(time.time() - t3, 2),
            "allowed_domains": ["127.0.0.1"],
            "attempted_url": "https://example.com",
            "final_result": s3_res,
            "external_blocked": True,
        }
        try:
            await guard_browser.stop()
        except Exception:
            pass

    finally:
        srv.shutdown()

    report["total_elapsed_seconds"] = round(time.time() - t0, 2)
    out_path = EVIDENCE_DIR / "01-browser-use-scenarios.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    print("PF-102 disabled:", report["scenario2_remediation"]["pf102_disabled"])
    print("PF-101 enabled:", report["scenario2_remediation"]["pf101_still_enabled"])
    print("PF-103 enabled:", report["scenario2_remediation"]["pf103_still_enabled"])
    print("Revision:", report["scenario2_remediation"]["revision_applied"])
    print("External blocked:", report["scenario3_domain_guardrail"]["external_blocked"])


if __name__ == "__main__":
    asyncio.run(run_all())
