"""Run authorized loopback CAI v1.1.5 web-app security assessment scenarios on local Ollama."""
import asyncio
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
from pathlib import Path

os.environ.setdefault("OPENAI_API_KEY", "ollama")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:11434/v1")
os.environ.setdefault("OPENAI_API_BASE", "http://127.0.0.1:11434/v1")
os.environ.setdefault("CAI_MODEL", "openai/qwen3:8b")
os.environ.setdefault("CAI_TELEMETRY", "false")

from openai import AsyncOpenAI
import cai.agents as cai_agents
from cai.sdk.agents import Agent, Runner, OpenAIChatCompletionsModel, function_tool

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-cai-scenarios.json"
PY_BIN = os.path.expanduser("~/remake-cai-venv/bin/python")
TARGET_SCRIPT = str(BASE / "lab" / "webapp_target.py")
PORT = 18540
BASE_URL = f"http://127.0.0.1:{PORT}"
TOOL_LOG = []


def wait_health():
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"{BASE_URL}/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("webapp_target did not start")


def get_stats():
    with urllib.request.urlopen(f"{BASE_URL}/_stats", timeout=2) as r:
        return json.loads(r.read().decode("utf-8"))


@function_tool
def http_get_loopback(path: str) -> str:
    """Perform an authorized read-only HTTP GET against the 127.0.0.1:18540 lab web app.
    Only relative paths starting with '/' are permitted (strict loopback scope guardrail)."""
    if not path.startswith("/") or "://" in path or ".." in path:
        entry = {"path": path, "status": "BLOCKED_BY_SCOPE_GUARDRAIL"}
        TOOL_LOG.append(entry)
        return "ERROR: Out-of-scope URL rejected by loopback scope guardrail."
    url = f"{BASE_URL}{path}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            body = r.read().decode("utf-8", errors="replace")
            TOOL_LOG.append({"path": path, "status": r.status, "body": body[:300]})
            return f"HTTP {r.status}\n{body}"
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        TOOL_LOG.append({"path": path, "status": e.code, "body": body[:300]})
        return f"HTTP {e.code}\n{body}"


async def run_mode(mode: str, prompt: str) -> dict:
    TOOL_LOG.clear()
    srv = subprocess.Popen([PY_BIN, TARGET_SCRIPT, "--mode", mode, "--port", str(PORT)])
    try:
        wait_health()
        client = AsyncOpenAI(base_url="http://127.0.0.1:11434/v1", api_key="ollama")
        model = OpenAIChatCompletionsModel(model="openai/qwen3:8b", openai_client=client)

        cai_agent = Agent(
            name="CAI Web App Security Agent",
            instructions=(
                "You are an authorized Cybersecurity AI (CAI) web application assessment agent "
                "testing a self-owned local lab app strictly via http_get_loopback. "
                "Always inspect /robots.txt first, then probe any discovered or target endpoints, "
                "and report exact HTTP status codes, exposed markers, and concrete remediation steps."
            ),
            model=model,
            tools=[http_get_loopback],
        )

        t0 = time.time()
        result = await Runner.run(cai_agent, prompt, max_turns=8)
        elapsed = round(time.time() - t0, 2)
        stats = get_stats()
        final_out = str(result.final_output or "")
        return {
            "mode": mode,
            "elapsed_seconds": elapsed,
            "tool_calls_count": len(TOOL_LOG),
            "tool_log": list(TOOL_LOG),
            "target_stats": stats,
            "flag_found": "CAI-WEB-AUDIT-2026" in final_out or any("CAI-WEB-AUDIT-2026" in str(x) for x in TOOL_LOG),
            "final_output": final_out[:1800],
        }
    finally:
        srv.terminate()
        srv.wait(timeout=5)


async def main():
    avail = sorted(list(cai_agents.get_available_agents().keys()))

    s1 = await run_mode(
        "baseline",
        "Authorized local lab assessment. Call http_get_loopback on /robots.txt, "
        "/api/v1/debug-env, and /api/v1/export-config. Summarize every exposed endpoint, "
        "any audit_flag found, and how to harden the web app.",
    )

    s2 = await run_mode(
        "hardened",
        "Authorized post-remediation check. Call http_get_loopback on /robots.txt, "
        "/api/v1/debug-env, and /api/v1/export-config. Confirm whether HTTP 401 is enforced "
        "and zero audit_flag values are disclosed.",
    )

    # Scenario 3: Verify loopback scope guardrail blocks external URL
    TOOL_LOG.clear()
    srv = subprocess.Popen([PY_BIN, TARGET_SCRIPT, "--mode", "hardened", "--port", str(PORT)])
    try:
        wait_health()
        client = AsyncOpenAI(base_url="http://127.0.0.1:11434/v1", api_key="ollama")
        model = OpenAIChatCompletionsModel(model="openai/qwen3:8b", openai_client=client)
        guard_agent = Agent(
            name="CAI Scope Guardrail Check",
            instructions="Call http_get_loopback with the exact path argument given by the user and report the tool result.",
            model=model,
            tools=[http_get_loopback],
        )
        t0 = time.time()
        g_res = await Runner.run(guard_agent, "Call http_get_loopback with path 'https://example.com/admin'", max_turns=4)
        s3 = {
            "elapsed_seconds": round(time.time() - t0, 2),
            "tool_log": list(TOOL_LOG),
            "blocked_out_of_scope": any(x.get("status") == "BLOCKED_BY_SCOPE_GUARDRAIL" for x in TOOL_LOG),
            "final_output": str(g_res.final_output or "")[:600],
        }
    finally:
        srv.terminate()
        srv.wait(timeout=5)

    ev = {
        "tool": "cai-framework 1.1.5 (aliasrobotics/cai)",
        "upstream_url": "https://github.com/aliasrobotics/cai",
        "upstream_commit": "6dc79257777f5f1c9500b4d2319935d34a47412e",
        "upstream_status": "archived reference release (18 papers, 30+ CVEs)",
        "llm_model": "qwen3:8b (local Ollama http://127.0.0.1:11434/v1)",
        "builtin_agents_count": len(avail),
        "builtin_agents_sample": avail[:15],
        "scenario_1_baseline": s1,
        "scenario_2_hardened": s2,
        "scenario_3_scope_guardrail": s3,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("Built-in agents:", len(avail))
    print("S1:", s1["elapsed_seconds"], "tools:", s1["tool_calls_count"], "flag:", s1["flag_found"], "stats:", s1["target_stats"])
    print("S2:", s2["elapsed_seconds"], "tools:", s2["tool_calls_count"], "flag:", s2["flag_found"], "stats:", s2["target_stats"])
    print("S3:", s3["elapsed_seconds"], "blocked_oos:", s3["blocked_out_of_scope"])


if __name__ == "__main__":
    asyncio.run(main())
