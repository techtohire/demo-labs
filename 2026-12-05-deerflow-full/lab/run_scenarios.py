"""Row 39: ByteDance DeerFlow 2.0 (deerflow-harness 2.3.0-dev) Deep-Research Harness Lab.

Runs DeerFlow 2.0's embedded Python `DeerFlowClient` completely offline against local Ollama
(`llama3.1:8b` via `langchain_openai:ChatOpenAI` in `lab/config.yaml`) with zero cloud API keys:
  - Scenario 1: Inventory DeerFlow 2.0 harness configuration (`list_models()`, `list_skills()`,
    `get_memory_status()`) and run a structured NetOps architecture deep-research brief
    comparing RPKI Origin Validation (RFC 6811), BGPsec (RFC 8205), and RFC 9234 Only-to-Customer
    (OTC) route-leak protection for an enterprise AS 65100 edge deployment.
  - Scenario 2: Verify DeerFlow 2.0's persistent memory subsystem (`create_memory_fact`,
    `get_memory`, `export_memory`) for cross-session NetOps architecture standards.
"""
import json
import os
import pathlib
import time

os.environ["DEER_FLOW_HOME"] = "/tmp/deerflow-lab-home"
os.environ["DEER_FLOW_CONFIG_PATH"] = "/mnt/c/Users/superuser/ag-lab/remakes/deerflow/lab/config.yaml"

from deerflow.client import DeerFlowClient

OUT_PATH = pathlib.Path("/mnt/c/Users/superuser/ag-lab/remakes/deerflow/evidence/01-deerflow-scenarios.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def main() -> None:
    pathlib.Path("/tmp/deerflow-lab-home").mkdir(parents=True, exist_ok=True)

    client = DeerFlowClient(
        config_path="/mnt/c/Users/superuser/ag-lab/remakes/deerflow/lab/config.yaml",
        model_name="local-llama31",
        thinking_enabled=False,
        subagent_enabled=False,
        plan_mode=False,
    )

    models = client.list_models()
    skills = client.list_skills()
    mem_status = client.get_memory_status()

    prompt = (
        "Write a structured NetOps architecture research brief for an enterprise edge router (AS 65100) "
        "comparing three BGP security controls: "
        "(1) RPKI Route Origin Validation (ROV, RFC 6811), "
        "(2) BGPsec path validation (RFC 8205), and "
        "(3) BGP Route Leak Prevention using the Only-to-Customer (OTC) attribute (RFC 9234). "
        "Include: a concise comparison table (threat mitigated, deployment maturity, router CPU impact), "
        "and a 3-step phased rollout plan starting with what an enterprise can deploy this quarter."
    )

    t0 = time.perf_counter()
    brief = client.chat(prompt, thread_id="netops-bgp-research-01")
    elapsed_s1 = round(time.perf_counter() - t0, 2)

    brief_str = str(brief)
    checks_s1 = {
        "mentions_rpki_rov": "RPKI" in brief_str and ("6811" in brief_str or "Origin" in brief_str),
        "mentions_bgpsec": "BGPsec" in brief_str or "8205" in brief_str,
        "mentions_rfc9234_otc": "9234" in brief_str or "OTC" in brief_str or "Only-to-Customer" in brief_str,
        "has_table_or_structured_sections": ("|" in brief_str) or ("###" in brief_str) or ("1." in brief_str),
        "non_empty_brief": len(brief_str) > 400,
    }

    # Scenario 2: Persistent memory fact creation & export
    t1 = time.perf_counter()
    created_fact = client.create_memory_fact(
        content="Enterprise AS 65100 edge standard: deploy RPKI ROV (RFC 6811) + RFC 9234 OTC before evaluating BGPsec.",
        category="context",
        confidence=0.95,
    )
    exported_mem = client.export_memory()
    elapsed_s2 = round(time.perf_counter() - t1, 2)

    evidence = {
        "tool": "ByteDance DeerFlow 2.0 (deerflow-harness 2.3.0-dev)",
        "upstream_url": "https://github.com/bytedance/deer-flow",
        "upstream_commit": "09ab6527cbe9ee4a36fd137acc8f8f765b50a2c4",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434/v1 via langchain_openai:ChatOpenAI)",
        "harness_inventory": {
            "models": models,
            "skills_count": len(skills.get("skills", [])) if isinstance(skills, dict) else len(skills),
            "memory_status": mem_status,
        },
        "scenario_1_bgp_research_brief": {
            "thread_id": "netops-bgp-research-01",
            "elapsed_seconds": elapsed_s1,
            "brief_chars": len(brief_str),
            "checks": checks_s1,
            "brief_excerpt": brief_str[:2400],
        },
        "scenario_2_persistent_memory": {
            "elapsed_seconds": elapsed_s2,
            "created_fact": created_fact,
            "exported_memory_keys": list(exported_mem.keys()) if isinstance(exported_mem, dict) else str(type(exported_mem)),
            "fact_persisted": "RFC 9234" in json.dumps(exported_mem),
        },
    }
    OUT_PATH.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    print(f"DeerFlow 2.0 S1: {elapsed_s1}s, {len(brief_str)} chars, checks={checks_s1}")
    print(f"DeerFlow 2.0 S2: {elapsed_s2}s, fact_persisted={evidence['scenario_2_persistent_memory']['fact_persisted']}")


if __name__ == "__main__":
    main()
