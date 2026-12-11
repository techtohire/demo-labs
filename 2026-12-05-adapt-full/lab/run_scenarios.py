#!/usr/bin/env python3
"""Live Cisco ADAPT (cisco-ie/adapt, commit fdcc52b) 5-agent LangGraph + local Ollama lab (Row 16)."""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

# Point PydanticAI's OpenAI provider strictly at local Ollama on loopback (zero cloud keys)
os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:11434/v1"
os.environ["OPENAI_API_KEY"] = "ollama"
os.environ["SMALL_MODEL"] = "openai:llama3.1-64k:latest"
os.environ["LARGE_MODEL"] = "openai:llama3.1-64k:latest"
os.environ["REASONER_MODEL"] = "openai:llama3.1-64k:latest"
os.environ["LOGFIRE_IGNORE_NO_CONFIG"] = "1"
os.environ["LOGFIRE_SEND_TO_LOGFIRE"] = "false"

ADAPT_DIR = Path("/tmp/remake-adapt-src")
EVIDENCE_DIR = Path("/mnt/c/Users/superuser/ag-lab/remakes/adapt/evidence")
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

os.chdir(ADAPT_DIR)
sys.path.insert(0, str(ADAPT_DIR))


def write_settings(test_name: str, adaptive_mode: bool = False, max_steps: int = 4):
    cfg = {
        "adaptive_mode": adaptive_mode,
        "custom_instructions": "",
        "debug_mode": False,
        "golden_rules": [
            "Restrict all troubleshooting steps strictly to read-only show commands; never enter configuration mode."
        ],
        "max_steps": max_steps,
        "simulation_mode": True,
        "step_mode": False,
        "test_mode": True,
        "test_name": test_name,
    }
    (ADAPT_DIR / "configuration" / "settings.yml").write_text(
        yaml.safe_dump(cfg, sort_keys=True), encoding="utf-8"
    )
    return cfg


async def run_adapt_scenario(test_name: str, adaptive_mode: bool = False, max_steps: int = 4) -> dict:
    cfg = write_settings(test_name, adaptive_mode=adaptive_mode, max_steps=max_steps)
    import graph as adapt_graph
    from agents.action_analyzer.agent import action_analyzer
    from agents.action_executor.agent import action_executor
    from agents.action_planner.agent import action_planner
    from agents.fault_summary.agent import agent as fault_summary_agent
    from agents.result_summary.agent import agent as result_summary_agent
    for ag in (action_analyzer, action_executor, action_planner, fault_summary_agent, result_summary_agent):
        if hasattr(ag, "_max_result_retries"):
            ag._max_result_retries = 5

    test_data = adapt_graph.load_test_data(test_name)
    alert_payload = test_data.get("alert_payload", "")
    thread_id = f"remake-{test_name}-{int(time.time())}"
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 40}

    init_state = {
        "latest_user_message": alert_payload,
        "messages": [],
        "inventory": {},
        "alert_raw_data": alert_payload,
        "fault_summary": None,
        "action_plan": [],
        "action_plan_remaining": [],
        "action_plan_history": [],
        "current_step_index": 0,
        "current_step": None,
        "action_executor_history": [],
        "execution_result": {},
        "analysis_report": None,
        "device_driver": None,
        "device_facts": {},
        "settings": cfg,
        "test_data": test_data,
    }

    t0 = time.time()
    stream_events = []
    nodes_visited = []
    captured = {}

    error_msg = None
    try:
        async for mode, chunk in adapt_graph.agentic_flow.astream(
            init_state, config=config, stream_mode=["updates", "custom"]
        ):
            if mode == "custom":
                stream_events.append(str(chunk)[:500])
            elif mode == "updates" and isinstance(chunk, dict):
                for node_name, upd in chunk.items():
                    nodes_visited.append(node_name)
                    if not isinstance(upd, dict):
                        continue
                    if upd.get("fault_summary") is not None:
                        fs = upd["fault_summary"]
                        captured["fault_summary"] = fs.model_dump() if hasattr(fs, "model_dump") else str(fs)
                    if upd.get("action_plan"):
                        captured["action_plan"] = [
                            s.model_dump() if hasattr(s, "model_dump") else str(s)
                            for s in upd["action_plan"]
                        ]
                    if upd.get("action_executor_history"):
                        captured["action_executor_history"] = [
                            (x.model_dump() if hasattr(x, "model_dump") else str(x))
                            for x in upd["action_executor_history"]
                        ]
                    if upd.get("analysis_report") is not None:
                        ar = upd["analysis_report"]
                        captured["analysis_report"] = ar.model_dump() if hasattr(ar, "model_dump") else str(ar)
    except Exception as exc:
        error_msg = f"{type(exc).__name__}: {exc}"
        print(f"ADAPT {test_name} stopped with {error_msg[:180]}")

    elapsed = round(time.time() - t0, 2)
    print(f"ADAPT {test_name} finished in {elapsed}s | nodes={nodes_visited} | events={len(stream_events)} | err={error_msg is not None}")
    return {
        "test_name": test_name,
        "adaptive_mode": adaptive_mode,
        "max_steps": max_steps,
        "elapsed_seconds": elapsed,
        "nodes_visited": nodes_visited,
        "error": error_msg,
        "stream_events_count": len(stream_events),
        "stream_events_tail": stream_events[-8:],
        "captured_state": captured,
    }


def test_alert_queue_api() -> dict:
    """Test ADAPT's built-in FastAPI Alert Queue on 127.0.0.1:18510."""
    t0 = time.time()
    uvicorn_bin = os.path.expanduser("~/remake-adapt-venv/bin/uvicorn")
    proc = subprocess.Popen(
        [uvicorn_bin, "alert_queue:app", "--host", "127.0.0.1", "--port", "18510", "--log-level", "warning"],
        cwd=str(ADAPT_DIR),
    )
    time.sleep(2.5)
    results = {}
    try:
        # 1. Enqueue valid synthetic RFC 5737 alert
        valid_alert = {
            "alert_id": "BGPDOWN-LAB-01",
            "device": "NCS5508-1",
            "severity": "high",
            "message": "BGP neighbor 198.51.100.1 is Down (Hold timer expired)",
        }
        req = urllib.request.Request(
            "http://127.0.0.1:18510/alerts",
            data=json.dumps(valid_alert).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                results["post_valid"] = {"status": r.status, "body": r.read().decode("utf-8")}
        except urllib.error.HTTPError as e:
            results["post_valid"] = {"status": e.code, "body": e.read().decode("utf-8")}

        # 2. Fetch queued alerts
        try:
            with urllib.request.urlopen("http://127.0.0.1:18510/alerts", timeout=5) as r:
                results["get_queue"] = {"status": r.status, "body": r.read().decode("utf-8")}
        except urllib.error.HTTPError as e:
            results["get_queue"] = {"status": e.code, "body": e.read().decode("utf-8")}

        # 3. Guardrail: invalid JSON payload -> expect 422 Unprocessable Entity
        bad_req = urllib.request.Request(
            "http://127.0.0.1:18510/alerts",
            data=b"not-valid-json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(bad_req, timeout=5) as r:
                results["post_invalid"] = {"status": r.status, "body": r.read().decode("utf-8")}
        except urllib.error.HTTPError as e:
            results["post_invalid"] = {"status": e.code, "body": e.read().decode("utf-8")[:300]}
    finally:
        proc.terminate()
        proc.wait(timeout=5)
    results["elapsed_seconds"] = round(time.time() - t0, 2)
    print("Alert Queue API results:", {k: v.get("status") for k, v in results.items() if isinstance(v, dict)})
    return results


async def main():
    t0 = time.time()
    s1 = await run_adapt_scenario("bgp_neighbor_down", adaptive_mode=False, max_steps=2)
    s2 = await run_adapt_scenario("interface_flap", adaptive_mode=True, max_steps=2)
    s3 = test_alert_queue_api()

    report = {
        "upstream_repo": "https://github.com/cisco-ie/adapt",
        "upstream_commit": "fdcc52b",
        "models": {
            "OPENAI_BASE_URL": "http://127.0.0.1:11434/v1",
            "SMALL_MODEL": "openai:llama3.1-64k:latest",
            "LARGE_MODEL": "openai:llama3.1-64k:latest",
            "REASONER_MODEL": "openai:llama3.1-64k:latest",
        },
        "scenario1_bgp_neighbor_down": s1,
        "scenario2_interface_flap_adaptive": s2,
        "scenario3_alert_queue_api": s3,
        "total_elapsed_seconds": round(time.time() - t0, 2),
    }

    out = EVIDENCE_DIR / "01-adapt-scenarios.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    asyncio.run(main())
