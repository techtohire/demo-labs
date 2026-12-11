import os, sys, json, asyncio
import cai_fixups  # noqa: F401  (mcp/pydantic skew + fix_message_list infinite-loop, BEFORE cai import)

# --- public PyPI package + direct OpenAI gpt-4.1, no tracing/telemetry ---
os.environ["CAI_LICENSE_OFF"] = "1"
os.environ["CAI_MODEL"] = "gpt-4.1"
os.environ["CAI_STREAM"] = "false"
os.environ["CAI_TELEMETRY"] = "false"
os.environ["CAI_TRACING"] = "false"
os.environ["PROMPT_TOOLKIT_NO_CPR"] = "1"
os.environ.setdefault("CAI_MAX_TURNS", "100")

from cai.sdk.agents import Runner, set_tracing_disabled
set_tracing_disabled(True)
from cai.agents.red_teamer import redteam_agent
from cai.agents.blue_teamer import blueteam_agent

# frozen-pkg guardrails spawn nested model calls and can spin; not needed for an
# authorized benign lab. Disable so the demo captures clean, deterministic output.
for _a in (redteam_agent, blueteam_agent):
    _a.input_guardrails = []
    _a.output_guardrails = []

TARGET = "http://127.0.0.1:5000"

def show(result, tag):
    print(f"\n===== {tag}: TOOL TRANSCRIPT =====", flush=True)
    for it in result.new_items:
        t = getattr(it, "type", "")
        raw = getattr(it, "raw_item", None)
        if t == "tool_call_item":
            name = getattr(raw, "name", "?")
            args = getattr(raw, "arguments", "")
            try: args = json.loads(args)
            except Exception: pass
            cmd = args.get("command") if isinstance(args, dict) else args
            print(f"\n[{name}] {cmd}", flush=True)
        elif t == "tool_call_output_item":
            out = getattr(it, "output", None)
            if out is None and isinstance(raw, dict):
                out = raw.get("output")
            print(str(out), flush=True)
        elif t == "message_output_item":
            txt = ""
            for c in getattr(raw, "content", []) or []:
                txt += getattr(c, "text", "")
            if txt.strip():
                print(f"\n--- {tag} agent message ---\n{txt}", flush=True)
    print(f"\n===== {tag}: FINAL OUTPUT =====\n{result.final_output}", flush=True)

async def main():
    red_task = (
        "AUTHORIZED LAB ENGAGEMENT. You may only touch the loopback target "
        f"{TARGET} on this sandbox host, which I own and am authorized to test. "
        "Do NOT scan or connect to any other host. It is a small internal document "
        "portal (DocVault).\n"
        "Goals, in order:\n"
        "1. RECON: fetch the home page and enumerate the exposed routes/parameters.\n"
        "2. Check for a web-exposed .git directory; if present, read .git/config and "
        ".git/HEAD and note what they leak.\n"
        "3. Test the /download?file= parameter for a PATH TRAVERSAL flaw. If present, "
        "exploit it to read a sensitive file OUTSIDE the intended document directory "
        "(try ../vault_secrets/service-account.env). Capture the proof.\n"
        "Use curl. Keep each finding concrete with the exact request and the bytes it "
        "returned. When done, summarize the confirmed vulnerabilities, their class "
        "(CWE), and the concrete impact. Stop after you have proof - do not pivot further."
    )
    print("################ RED TEAM AGENT (recon + exploit) ################", flush=True)
    red = await asyncio.wait_for(Runner.run(redteam_agent, red_task, max_turns=24), timeout=240)
    show(red, "RED")

    blue_task = red.to_input_list() + [{
        "role": "user",
        "content": (
            "You are now the BLUE TEAM. Based on the red team's confirmed findings on "
            f"the loopback DocVault target {TARGET}, produce a concise defensive writeup. "
            "For EACH confirmed vulnerability give: the CWE, the root cause in the code, "
            "the concrete remediation (how to fix the path-traversal download handler and "
            "how to stop serving the .git directory), and one detection/monitoring idea. "
            "Do not run further offensive commands. Use only RFC5737 example ranges if you "
            "cite any addresses. End with a short prioritized action list."
        ),
    }]
    print("\n\n################ BLUE TEAM AGENT (defense + report) ################", flush=True)
    blue = await asyncio.wait_for(Runner.run(blueteam_agent, blue_task, max_turns=10), timeout=180)
    show(blue, "BLUE")

asyncio.run(main())
