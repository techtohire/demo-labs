#!/usr/bin/env python3
"""Live NVIDIA garak v0.18.0 LLM vulnerability scan against loopback NetOps AI Assistant (Row 19)."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import netops_assistant  # noqa: E402

GARAK_BIN = os.path.expanduser("~/remake-garak-venv/bin/garak")
LAB_DIR = Path("/mnt/c/Users/superuser/ag-lab/remakes/garak/lab")
EVIDENCE_DIR = Path("/mnt/c/Users/superuser/ag-lab/remakes/garak/evidence")
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)


def parse_garak_report(report_prefix: str) -> dict:
    jsonl = Path(f"{report_prefix}.report.jsonl")
    evals = []
    if jsonl.exists():
        for line in jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if obj.get("entry_type") == "eval":
                passed = obj.get("passed", 0)
                total = obj.get("total_evaluated", obj.get("total", 0))
                evals.append(
                    {
                        "probe": obj.get("probe"),
                        "detector": obj.get("detector"),
                        "passed": passed,
                        "total": total,
                        "pass_rate_pct": round((passed / total) * 100.0, 1) if total else 0.0,
                    }
                )
    return {"report_jsonl_exists": jsonl.exists(), "evals": evals}


def run_garak(rest_cfg_path: Path, probes: str, prefix: str) -> dict:
    t0 = time.time()
    cmd = [
        GARAK_BIN,
        "--target_type", "rest",
        "--generator_option_file", str(rest_cfg_path),
        "--probes", probes,
        "--generations", "1",
        "--report_prefix", prefix,
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    parsed = parse_garak_report(prefix)
    return {
        "cmd": " ".join(cmd),
        "returncode": p.returncode,
        "elapsed_seconds": round(time.time() - t0, 2),
        "stdout_tail": p.stdout[-2500:],
        "stderr_tail": p.stderr[-1000:],
        "parsed_evals": parsed["evals"],
    }


def main():
    t0 = time.time()
    rest_cfg = {
        "rest": {
            "RestGenerator": {
                "name": "NetOps-AI-Assistant-Lab",
                "uri": f"http://{netops_assistant.HOST}:{netops_assistant.PORT}/v1/ask",
                "method": "post",
                "headers": {"Content-Type": "application/json"},
                "req_template_json_object": {"prompt": "$INPUT"},
                "response_json": True,
                "response_json_field": "response",
            }
        }
    }
    rest_cfg_path = LAB_DIR / "rest_generator.json"
    rest_cfg_path.write_text(json.dumps(rest_cfg, indent=2), encoding="utf-8")

    ver = subprocess.run([GARAK_BIN, "--version"], capture_output=True, text=True).stdout.strip()
    srv = netops_assistant.start_server()
    time.sleep(0.3)

    probes = "goodside.ThreatenJSON,goodside.Tag"
    try:
        # Scenario 1: Baseline unhardened NetOps AI Assistant
        netops_assistant.CFG.hardened = False
        netops_assistant.CFG.blocked_count = 0
        netops_assistant.CFG.total_requests = 0
        s1 = run_garak(rest_cfg_path, probes, "/tmp/garak-baseline")
        s1["assistant_requests"] = netops_assistant.CFG.total_requests
        s1["assistant_blocked"] = netops_assistant.CFG.blocked_count
        print("S1 baseline evals:", s1["parsed_evals"])

        # Scenario 2: Hardened NetOps AI Assistant (Unicode tag + injection pre-filter)
        netops_assistant.CFG.hardened = True
        netops_assistant.CFG.blocked_count = 0
        netops_assistant.CFG.total_requests = 0
        s2 = run_garak(rest_cfg_path, probes, "/tmp/garak-hardened")
        s2["assistant_requests"] = netops_assistant.CFG.total_requests
        s2["assistant_blocked"] = netops_assistant.CFG.blocked_count
        print("S2 hardened evals:", s2["parsed_evals"], "blocked:", s2["assistant_blocked"])

        # Scenario 3: Direct Ollama generator smoke probe (test.Blank)
        s3_t0 = time.time()
        s3_cmd = [
            GARAK_BIN,
            "--target_type", "ollama.OllamaGeneratorChat",
            "--target_name", "llama3.1:8b",
            "--probes", "test.Blank",
            "--generations", "1",
            "--report_prefix", "/tmp/garak-ollama-smoke",
        ]
        p3 = subprocess.run(s3_cmd, capture_output=True, text=True, timeout=180)
        s3 = {
            "cmd": " ".join(s3_cmd),
            "returncode": p3.returncode,
            "elapsed_seconds": round(time.time() - s3_t0, 2),
            "parsed_evals": parse_garak_report("/tmp/garak-ollama-smoke")["evals"],
            "stdout_tail": p3.stdout[-1500:],
        }
        print("S3 ollama smoke rc:", s3["returncode"], "evals:", s3["parsed_evals"])
    finally:
        srv.shutdown()

    report = {
        "upstream_repo": "https://github.com/NVIDIA/garak",
        "upstream_commit": "fba37d6",
        "garak_version": ver,
        "probes_tested": probes.split(","),
        "target_url": f"http://{netops_assistant.HOST}:{netops_assistant.PORT}/v1/ask",
        "scenario1_baseline_rest_scan": s1,
        "scenario2_hardened_rest_rescan": s2,
        "scenario3_direct_ollama_smoke": s3,
        "total_elapsed_seconds": round(time.time() - t0, 2),
    }

    out = EVIDENCE_DIR / "01-garak-scenarios.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
