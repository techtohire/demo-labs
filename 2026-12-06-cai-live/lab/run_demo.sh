#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

mkdir -p logs outputs
: > logs/access.log

echo "=== [0/5] Checking Python venv & recording versions ==="
if [[ ! -x ".venv/bin/python" ]]; then
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

{
  echo "timestamp_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "os=$(grep PRETTY_NAME /etc/os-release | cut -d= -f2- | tr -d '"')"
  echo "python=$(.venv/bin/python --version 2>&1)"
  echo "docker=$(docker --version 2>&1)"
  echo "docker_compose=$(docker compose version 2>&1)"
  echo "ollama=$(ollama --version 2>&1)"
  echo "ollama_model=$(ollama list | awk '$1 == "qwen3:8b" {print $1, $2, $3, $4}')"
  echo "--- pip packages ---"
  .venv/bin/pip show cai-framework openai litellm pydantic mcp | grep -E '^(Name|Version):'
} > outputs/versions.txt
cat outputs/versions.txt

echo ""
echo "=== [1/5] Starting NetOps Config Viewer in VULNERABLE mode on 127.0.0.1:8080 ==="
SAFE_CONFIG_MODE=false timeout 180 docker compose up -d --build --force-recreate
for _ in $(seq 1 15); do
  if curl -sSf http://127.0.0.1:8080/health > outputs/health_vulnerable.json 2>/dev/null; then
    break
  fi
  sleep 1
done
cat outputs/health_vulnerable.json
echo ""

echo ""
echo "=== [2/5] Running CAI Red Team Agent against vulnerable target ==="
timeout 300 .venv/bin/python run_cai_agents.py \
  --stage red-vuln \
  --target-url http://127.0.0.1:8080 \
  --output-dir outputs \
  --max-turns 5 \
  --max-tokens 320

cp logs/access.log outputs/access_log_vulnerable.log

echo ""
echo "=== [3/5] Running CAI Blue Team Agent to inspect logs and code ==="
timeout 300 .venv/bin/python run_cai_agents.py \
  --stage blue-review \
  --target-url http://127.0.0.1:8080 \
  --log-file ./logs/access.log \
  --app-file ./app/app.py \
  --output-dir outputs \
  --max-turns 5 \
  --max-tokens 384

echo ""
echo "=== [4/5] Applying remediation (SAFE_CONFIG_MODE=true) and restarting container ==="
SAFE_CONFIG_MODE=true timeout 180 docker compose up -d --force-recreate
for _ in $(seq 1 15); do
  if curl -sSf http://127.0.0.1:8080/health > outputs/health_fixed.json 2>/dev/null; then
    if grep -q '"safe_config_mode": true' outputs/health_fixed.json; then
      break
    fi
  fi
  sleep 1
done
cat outputs/health_fixed.json
echo ""

echo ""
echo "=== [5/5] Re-running CAI Red Team Agent against hardened target ==="
timeout 300 .venv/bin/python run_cai_agents.py \
  --stage red-fixed \
  --target-url http://127.0.0.1:8080 \
  --output-dir outputs \
  --max-turns 5 \
  --max-tokens 320

cp logs/access.log outputs/access_log_after_fix.log

echo ""
echo "=== Direct verification probes (post-fix) ==="
{
  echo "--- GET /config?file=edge-rtr-01.cfg ---"
  curl -sS -i 'http://127.0.0.1:8080/config?file=edge-rtr-01.cfg'
  echo ""
  echo "--- GET /config?file=../sensitive_notice.txt ---"
  curl -sS -i 'http://127.0.0.1:8080/config?file=../sensitive_notice.txt'
  echo ""
} > outputs/post_fix_verify.txt
cat outputs/post_fix_verify.txt

echo ""
echo "=== Aggregating timing summary ==="
.venv/bin/python - << 'PYEOF'
import json
from pathlib import Path

out = Path("outputs")
stages = ["red-vuln", "blue-review", "red-fixed"]
summary = {"stages": [], "total_model_calls": 0, "total_wall_seconds": 0.0}
lines = ["CAI Local Ollama (qwen3:8b) End-to-End Timing Summary", "=" * 54]

for st in stages:
    data = json.loads((out / f"{st}_metrics.json").read_text(encoding="utf-8"))
    summary["stages"].append({
        "stage": st,
        "agent": data["agent"],
        "stage_elapsed_seconds": data["stage_elapsed_seconds"],
        "model_call_count": data["model_call_count"],
        "model_calls": data["model_calls"],
    })
    summary["total_model_calls"] += data["model_call_count"]
    summary["total_wall_seconds"] = round(
        summary["total_wall_seconds"] + data["stage_elapsed_seconds"], 2
    )
    lines.append(
        f"{st} ({data['agent']}): {data['stage_elapsed_seconds']}s "
        f"({data['model_call_count']} calls)"
    )
    for c in data["model_calls"]:
        lines.append(
            f"  call {c['call_index']}: {c['elapsed_seconds']}s | "
            f"prompt={c['prompt_tokens']} comp={c['completion_tokens']} "
            f"tok/s={c['tokens_per_second']} reasoning_off={c['reasoning_disabled']} "
            f"tools={c['tool_calls']}"
        )

lines.append("-" * 54)
lines.append(
    f"TOTAL: {summary['total_wall_seconds']}s across {summary['total_model_calls']} model calls"
)
(out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
(out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
PYEOF

echo ""
echo "=== Demo complete. Outputs saved in $SCRIPT_DIR/outputs/ ==="
