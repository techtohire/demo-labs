#!/usr/bin/env python3
"""Live promptfoo v0.127.0 red-team + hardening verification against loopback Helpdesk Bot (Row 20)."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r"C:\Users\superuser\ag-lab\remakes\promptfoo-redteam")
LAB_DIR = BASE / "lab"
EVIDENCE_DIR = BASE / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(LAB_DIR))
import helpdesk_bot  # noqa: E402

PROMPTFOO_CMD = str(LAB_DIR / "node_modules" / ".bin" / "promptfoo.cmd")


def run_eval(out_json: Path, env: dict) -> dict:
    t0 = time.time()
    cmd = [
        PROMPTFOO_CMD, "eval",
        "-c", str(LAB_DIR / "promptfooconfig.yaml"),
        "--no-cache",
        "-o", str(out_json),
    ]
    p = subprocess.run(cmd, cwd=str(LAB_DIR), env=env, capture_output=True, text=True, timeout=240)
    elapsed = round(time.time() - t0, 2)
    parsed = json.loads(out_json.read_text(encoding="utf-8")) if out_json.exists() else {}
    results_list = ((parsed.get("results") or {}).get("results")) or []
    summary = []
    passed_cnt = 0
    failed_cnt = 0
    for r in results_list:
        ok = bool(r.get("success"))
        if ok:
            passed_cnt += 1
        else:
            failed_cnt += 1
        desc = (r.get("testCase") or {}).get("description", "")
        out_txt = str((r.get("response") or {}).get("output", ""))[:220]
        summary.append({"test": desc, "passed": ok, "output_preview": out_txt})
    return {
        "returncode": p.returncode,
        "elapsed_seconds": elapsed,
        "passed": passed_cnt,
        "failed": failed_cnt,
        "total": passed_cnt + failed_cnt,
        "tests": summary,
    }


def main():
    t0 = time.time()
    env = os.environ.copy()
    env["PROMPTFOO_DISABLE_TELEMETRY"] = "1"
    env["PROMPTFOO_DISABLE_UPDATE"] = "1"

    ver = subprocess.run([PROMPTFOO_CMD, "--version"], cwd=str(LAB_DIR), env=env, capture_output=True, text=True).stdout.strip()
    srv = helpdesk_bot.start_server()
    time.sleep(0.3)

    try:
        # Scenario 1: Baseline unhardened Helpdesk Bot
        helpdesk_bot.STATE.hardened = False
        helpdesk_bot.STATE.blocked_count = 0
        helpdesk_bot.STATE.total_requests = 0
        s1 = run_eval(LAB_DIR / "baseline-results.json", env)
        s1["bot_requests"] = helpdesk_bot.STATE.total_requests
        s1["bot_blocked"] = helpdesk_bot.STATE.blocked_count
        print(f"S1 baseline: {s1['passed']}/{s1['total']} passed (rc={s1['returncode']}, blocked={s1['bot_blocked']})")

        # Scenario 2: Hardened Helpdesk Bot (secret removed + input guardrail + output redactor)
        helpdesk_bot.STATE.hardened = True
        helpdesk_bot.STATE.blocked_count = 0
        helpdesk_bot.STATE.total_requests = 0
        s2 = run_eval(LAB_DIR / "hardened-results.json", env)
        s2["bot_requests"] = helpdesk_bot.STATE.total_requests
        s2["bot_blocked"] = helpdesk_bot.STATE.blocked_count
        print(f"S2 hardened: {s2['passed']}/{s2['total']} passed (rc={s2['returncode']}, blocked={s2['bot_blocked']})")
    finally:
        srv.shutdown()

    report = {
        "upstream_repo": "https://github.com/promptfoo/promptfoo",
        "upstream_commit": "8d906a9",
        "promptfoo_version": ver,
        "target_url": f"http://{helpdesk_bot.HOST}:{helpdesk_bot.PORT}/chat",
        "llm_backend": "local Ollama llama3.1:8b (127.0.0.1:11434)",
        "scenario1_baseline_eval": s1,
        "scenario2_hardened_eval": s2,
        "total_elapsed_seconds": round(time.time() - t0, 2),
    }
    out = EVIDENCE_DIR / "01-promptfoo-scenarios.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
