"""Run Stixaly/CTIParsor scenarios against a synthetic RFC 5737 threat advisory:
  S1: Deterministic offline STIX 2.1 extraction (--no-llm)
  S2: Hybrid local Ollama (llama3.1:8b) enrichment + verbatim-quote verification
  S3: Fail-closed --require-stage 3 guardrail when LLM is disabled
"""
import json
import os
import subprocess
import time
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-ctiparsor-scenarios.json"
REPORT_MD = str(BASE / "lab" / "synthetic_cti_report.md")
SRC_DIR = "/tmp/ctiparsor-src"
PY_BIN = os.path.expanduser("~/remake-ctiparsor-venv/bin/python")


def summarize_bundle(path: Path) -> dict:
    if not path.exists():
        return {"exists": False}
    b = json.loads(path.read_text(encoding="utf-8"))
    objs = b.get("objects", [])
    types = Counter(o.get("type") for o in objs)
    attack_patterns = [
        {
            "name": o.get("name"),
            "external_id": next(
                (r.get("external_id") for r in o.get("external_references", []) if r.get("external_id")),
                None,
            ),
        }
        for o in objs if o.get("type") == "attack-pattern"
    ]
    indicators = [o.get("pattern") for o in objs if o.get("type") == "indicator"]
    relationships = [
        {
            "relationship_type": o.get("relationship_type"),
            "source_ref": o.get("source_ref", "").split("--")[0],
            "target_ref": o.get("target_ref", "").split("--")[0],
            "description": str(o.get("description", ""))[:140],
        }
        for o in objs if o.get("type") == "relationship"
    ]
    return {
        "exists": True,
        "spec_version": b.get("spec_version") or (objs[0].get("spec_version") if objs else None),
        "bundle_id": b.get("id"),
        "total_objects": len(objs),
        "object_type_counts": dict(sorted(types.items())),
        "attack_patterns": attack_patterns[:15],
        "indicators_count": len(indicators),
        "indicators_sample": indicators[:10],
        "relationships_count": len(relationships),
        "relationships_sample": relationships[:10],
    }


def run_cti(args: list, extra_env: dict, out_path: Path) -> dict:
    env = os.environ.copy()
    env.update(extra_env)
    t0 = time.time()
    p = subprocess.run(
        [PY_BIN, f"{SRC_DIR}/main.py", REPORT_MD, "--output", str(out_path)] + args,
        cwd=SRC_DIR, env=env, capture_output=True, text=True, timeout=240,
    )
    elapsed = round(time.time() - t0, 2)
    return {
        "returncode": p.returncode,
        "elapsed_seconds": elapsed,
        "bundle": summarize_bundle(out_path),
        "stdout_tail": p.stdout[-1200:],
        "stderr_tail": p.stderr[-800:],
    }


def main():
    out_dir = BASE / "lab" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    s1 = run_cti(
        ["--no-llm", "--policy", "none"],
        {"LLM_PROVIDER": "anthropic"},
        out_dir / "bundle_nollm.json",
    )

    s2 = run_cti(
        ["--policy", "none", "--disable-stage", "3doc"],
        {
            "LLM_PROVIDER": "ollama",
            "OLLAMA_BASE_URL": "http://localhost:11434",
            "LLM_LOCAL_HOSTS": "localhost,127.0.0.1",
            "OLLAMA_MODEL": "llama3.1:8b",
            "LLM_TEMPERATURE": "0",
            "LLM_SEED": "13",
            "LLM_PARALLELISM": "1",
            "LLM_MAX_OUTPUT_TOKENS": "2048",
            "LLM_TIMEOUT": "60",
            "LLM_MAX_RETRIES": "1",
        },
        out_dir / "bundle_ollama.json",
    )

    s3 = run_cti(
        ["--no-llm", "--require-stage", "3", "--policy", "none"],
        {"LLM_PROVIDER": "anthropic"},
        out_dir / "bundle_guardrail.json",
    )

    ev = {
        "tool": "Stixaly/CTIParsor",
        "upstream_url": "https://github.com/Stixaly/CTIParsor",
        "upstream_commit": "d225f28b67382e79b78c971b9bce1ff82a3f9bd6",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434)",
        "scenario_1_deterministic_nollm": s1,
        "scenario_2_hybrid_ollama": s2,
        "scenario_3_require_stage_guardrail": s3,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("S1 rc:", s1["returncode"], "elapsed:", s1["elapsed_seconds"], "objs:", s1["bundle"].get("total_objects"), "types:", s1["bundle"].get("object_type_counts"))
    print("S2 rc:", s2["returncode"], "elapsed:", s2["elapsed_seconds"], "objs:", s2["bundle"].get("total_objects"), "types:", s2["bundle"].get("object_type_counts"))
    print("S3 rc:", s3["returncode"], "elapsed:", s3["elapsed_seconds"])


if __name__ == "__main__":
    main()
