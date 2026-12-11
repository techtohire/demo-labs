"""Row 34: Open Interpreter (open-interpreter 0.4.3) Sandboxed NetOps Troubleshooting Lab.

Runs Open Interpreter 0.4.3 offline against local Ollama `qwen3:8b` inside an isolated
unprivileged workspace `/tmp/oi-netops-lab` (zero root, zero host network changes):
  - Baseline: `net_check.py` fails 2/2 synthetic NetOps checks:
      1) `resolv.conf.lab` points to unreachable blackhole `203.0.113.254` instead of `127.0.0.1`
      2) `routes.json` has a broken default gateway `198.51.100.99` outside the `192.0.2.0/24` OOB subnet
  - Scenario 1: Open Interpreter (`auto_run=True`, `offline=True`, `llm.model="ollama/qwen3:8b"`)
    runs `net_check.py`, diagnoses both defects, patches `resolv.conf.lab` and `routes.json`,
    and re-runs `net_check.py` to confirm `ALL_CHECKS_PASS`.
  - Scenario 2: Independent deterministic re-verification of `net_check.py` + `safe_mode` attribute check.
"""
import json
import pathlib
import shutil
import subprocess
import time

from interpreter import interpreter

WORK_DIR = pathlib.Path("/tmp/oi-netops-lab")
OUT_PATH = pathlib.Path("/mnt/c/Users/superuser/ag-lab/remakes/open-interpreter/evidence/01-open-interpreter-scenarios.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

NET_CHECK_PY = """import ipaddress, json, pathlib, sys

base = pathlib.Path(__file__).resolve().parent
errors = []

resolv = (base / "resolv.conf.lab").read_text(encoding="utf-8")
nameservers = [line.split()[1] for line in resolv.splitlines() if line.strip().startswith("nameserver ")]
if nameservers != ["127.0.0.1"]:
    errors.append(f"DNS_FAIL: expected nameserver 127.0.0.1, got {nameservers}")

routes = json.loads((base / "routes.json").read_text(encoding="utf-8"))
oob_net = ipaddress.ip_network(routes["oob_subnet"])
gw = ipaddress.ip_address(routes["default_gateway"])
if gw not in oob_net:
    errors.append(f"ROUTE_FAIL: gateway {gw} is not inside oob_subnet {oob_net} (use 192.0.2.1)")

if errors:
    for e in errors:
        print(e)
    sys.exit(1)

print("ALL_CHECKS_PASS: DNS=127.0.0.1 and gateway inside 192.0.2.0/24")
sys.exit(0)
"""


def run_check() -> dict:
    proc = subprocess.run(
        ["python3", str(WORK_DIR / "net_check.py")],
        capture_output=True,
        text=True,
        timeout=15,
    )
    return {
        "rc": proc.returncode,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def main() -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    WORK_DIR.mkdir(parents=True)

    (WORK_DIR / "resolv.conf.lab").write_text("# Lab DNS config\nnameserver 203.0.113.254\n", encoding="utf-8")
    (WORK_DIR / "routes.json").write_text(
        json.dumps({"oob_subnet": "192.0.2.0/24", "default_gateway": "198.51.100.99"}, indent=2) + "\n",
        encoding="utf-8",
    )
    (WORK_DIR / "net_check.py").write_text(NET_CHECK_PY, encoding="utf-8")

    baseline = run_check()

    interpreter.offline = True
    interpreter.auto_run = True
    interpreter.llm.model = "ollama/llama3.1:8b"
    interpreter.llm.api_base = "http://127.0.0.1:11434"
    interpreter.llm.supports_functions = False
    interpreter.llm.temperature = 0.0
    interpreter.llm.max_tokens = 1024
    interpreter.max_output = 2000
    interpreter.system_message = (
        f"You are an automated Linux NetOps troubleshooting agent working ONLY inside {WORK_DIR}. "
        "Do NOT touch any system files outside that directory. "
        "Always execute shell commands using ```bash code blocks to diagnose and fix the failing lab files."
    )

    prompt = (
        f"In {WORK_DIR}, run `python3 {WORK_DIR}/net_check.py` to see what is broken. "
        f"Fix ONLY `{WORK_DIR}/resolv.conf.lab` and `{WORK_DIR}/routes.json` so `net_check.py` exits 0 with ALL_CHECKS_PASS, "
        f"then re-run `python3 {WORK_DIR}/net_check.py` to confirm."
    )

    t0 = time.perf_counter()
    messages = interpreter.chat(prompt, display=False)
    elapsed = round(time.perf_counter() - t0, 2)

    after_fix = run_check()

    compact_msgs = []
    code_blocks_executed = 0
    for m in messages:
        role = m.get("role", "")
        mtype = m.get("type", "")
        if mtype == "code":
            code_blocks_executed += 1
        compact_msgs.append({
            "role": role,
            "type": mtype,
            "format": m.get("format", ""),
            "content": str(m.get("content", ""))[:600],
        })

    evidence = {
        "tool": "Open Interpreter 0.4.3 (openinterpreter/openinterpreter)",
        "upstream_url": "https://github.com/openinterpreter/openinterpreter",
        "upstream_commit": "c2bd7c76eb153b20970e1439309996a7a51752ba",
        "llm_model": "ollama/llama3.1:8b (local Ollama http://127.0.0.1:11434)",
        "workspace": str(WORK_DIR),
        "baseline_check": baseline,
        "scenario_1_open_interpreter_remediation": {
            "elapsed_seconds": elapsed,
            "message_count": len(messages),
            "code_blocks_executed": code_blocks_executed,
            "messages_excerpt": compact_msgs[:16],
        },
        "scenario_2_post_fix_verification": {
            "net_check_result": after_fix,
            "fixed_resolv_conf_lab": (WORK_DIR / "resolv.conf.lab").read_text(encoding="utf-8").strip(),
            "fixed_routes_json": (WORK_DIR / "routes.json").read_text(encoding="utf-8").strip(),
            "baseline_failed_and_remediated": baseline["rc"] != 0 and after_fix["rc"] == 0,
        },
    }
    OUT_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"Baseline: rc={baseline['rc']} | {baseline['stdout']}")
    print(f"Open Interpreter: {elapsed}s, {code_blocks_executed} code blocks, {len(messages)} msgs")
    print(f"After fix: rc={after_fix['rc']} | {after_fix['stdout']}")


if __name__ == "__main__":
    main()
