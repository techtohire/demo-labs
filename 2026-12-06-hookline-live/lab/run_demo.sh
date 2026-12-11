#!/usr/bin/env bash
set -euo pipefail

# Repeatable end-to-end Hookline offline SOC triage demo runner.
# Usage: bash run_demo.sh [WORKDIR]
# Default WORKDIR: $HOME/swarm-hook (overrideable via $1)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKDIR="${1:-$HOME/swarm-hook}"
PINS_FILE="$SCRIPT_DIR/pins.env"
CONFIG_SRC="$SCRIPT_DIR/hookline.toml"
PATCH_SRC="$SCRIPT_DIR/patches/ollama-disable-think.patch"
FIXTURES_SRC="$SCRIPT_DIR/fixtures"

if [[ ! -f "$PINS_FILE" ]]; then
  echo "ERROR: missing $PINS_FILE" >&2
  exit 1
fi
# shellcheck disable=SC1090
source "$PINS_FILE"

mkdir -p "$WORKDIR" "$WORKDIR/out" "$WORKDIR/fixtures" "$WORKDIR/patches"

# Copy config, patch, and fixtures into WORKDIR if running from another location
if [[ "$(realpath "$CONFIG_SRC")" != "$(realpath -m "$WORKDIR/hookline.toml")" ]]; then
  cp -f "$CONFIG_SRC" "$WORKDIR/hookline.toml"
fi
if [[ "$(realpath "$PATCH_SRC")" != "$(realpath -m "$WORKDIR/patches/ollama-disable-think.patch")" ]]; then
  cp -f "$PATCH_SRC" "$WORKDIR/patches/ollama-disable-think.patch"
fi
if [[ "$(realpath "$FIXTURES_SRC")" != "$(realpath -m "$WORKDIR/fixtures")" ]]; then
  cp -f "$FIXTURES_SRC"/*.eml "$WORKDIR/fixtures/"
fi

CONFIG_FILE="$WORKDIR/hookline.toml"
PATCH_FILE="$WORKDIR/patches/ollama-disable-think.patch"
FIXTURES_DIR="$WORKDIR/fixtures"
REPO_DIR="$WORKDIR/hookline"
VENV_DIR="$WORKDIR/.venv"
OUT_DIR="$WORKDIR/out"

echo "=== [1/7] Checking prerequisites ==="
if ! python3 -m venv --help >/dev/null 2>&1 || ! dpkg -s python3.12-venv >/dev/null 2>&1; then
  echo "Installing python3.12-venv..."
  sudo apt-get update -qq
  sudo apt-get install -y -qq python3.12-venv
fi

if ! curl -sf "$OLLAMA_URL/api/tags" >/dev/null; then
  echo "ERROR: Ollama is not reachable at $OLLAMA_URL" >&2
  exit 1
fi

echo "=== [2/7] Cloning and pinning Hookline ($HOOKLINE_COMMIT) ==="
if [[ ! -d "$REPO_DIR/.git" ]]; then
  git clone "$UPSTREAM_REPO" "$REPO_DIR"
fi
git -C "$REPO_DIR" fetch --quiet origin
git -C "$REPO_DIR" checkout -f "$HOOKLINE_COMMIT"
git -C "$REPO_DIR" reset --hard "$HOOKLINE_COMMIT"
git -C "$REPO_DIR" clean -fd

echo "=== [3/7] Applying Ollama disable-think patch ==="
git -C "$REPO_DIR" apply --check "$PATCH_FILE"
git -C "$REPO_DIR" apply "$PATCH_FILE"
git -C "$REPO_DIR" diff --stat

echo "=== [4/7] Creating virtual environment and installing Hookline ==="
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet "$REPO_DIR"
"$VENV_DIR/bin/pip" freeze > "$OUT_DIR/requirements-freeze.txt"

HOOKLINE="$VENV_DIR/bin/hookline"

echo "=== [5/7] Recording runtime versions and effective config ==="
{
  echo "hookline_cli=$($HOOKLINE --version)"
  echo "hookline_commit=$(git -C "$REPO_DIR" rev-parse HEAD)"
  echo "python_version=$("$VENV_DIR/bin/python" --version)"
  echo "ollama_version=$(ollama --version)"
  echo "ollama_url=$OLLAMA_URL"
  echo "ollama_model=$OLLAMA_MODEL"
  echo "ollama_think=${HOOKLINE_OLLAMA_THINK:-false}"
} | tee "$OUT_DIR/versions.txt"

"$HOOKLINE" -c "$CONFIG_FILE" config > "$OUT_DIR/config.txt"

FIXTURES=(
  "01_homoglyph_phish.eml"
  "02_ceo_wire_bec.eml"
  "03_benign_netops_maint.eml"
)

echo "=== [6/7] Running heuristics-only and local Ollama ($OLLAMA_MODEL) analyses ==="
TIMINGS_CSV="$OUT_DIR/timings.csv"
echo "fixture,mode,wall_seconds" > "$TIMINGS_CSV"

for fname in "${FIXTURES[@]}"; do
  base="${fname%.eml}"
  eml="$FIXTURES_DIR/$fname"

  echo "--- Heuristics-only: $fname ---"
  t0="$(date +%s.%N)"
  "$HOOKLINE" -c "$CONFIG_FILE" analyze "$eml" --no-ai --no-intel \
    -f json -o "$OUT_DIR/${base}_heuristics.json" >/dev/null
  t1="$(date +%s.%N)"
  dt="$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.3f", b - a }')"
  echo "${base},heuristics,${dt}" >> "$TIMINGS_CSV"
  echo "  wall_seconds (heuristics): ${dt}s"

  "$HOOKLINE" -c "$CONFIG_FILE" analyze "$eml" --no-ai --no-intel \
    > "$OUT_DIR/${base}_heuristics.txt"

  echo "--- Local Ollama ($OLLAMA_MODEL): $fname ---"
  t0="$(date +%s.%N)"
  "$HOOKLINE" -c "$CONFIG_FILE" analyze "$eml" --no-intel \
    -f json -o "$OUT_DIR/${base}_ai.json" >/dev/null
  t1="$(date +%s.%N)"
  dt="$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.3f", b - a }')"
  echo "${base},ai,${dt}" >> "$TIMINGS_CSV"
  echo "  wall_seconds (ollama_ai):  ${dt}s"

  # Render exact Hookline terminal report from the saved JSON (avoids a duplicate LLM call)
  "$VENV_DIR/bin/python" - "$OUT_DIR/${base}_ai.json" "$OUT_DIR/${base}_ai.txt" <<'PYRENDER'
import pathlib
import sys
from rich.console import Console
from hookline.models.report import Report
from hookline.reporting.terminal import render_terminal

src, dst = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
report = Report.model_validate_json(src.read_text(encoding="utf-8"))
with dst.open("w", encoding="utf-8") as fh:
    console = Console(file=fh, width=100, no_color=True, highlight=False)
    render_terminal(report, console)
PYRENDER
done

echo "=== [7/7] Inspecting redaction and prompt-injection defenses (show-prompt) ==="
for fname in "${FIXTURES[@]}"; do
  base="${fname%.eml}"
  eml="$FIXTURES_DIR/$fname"
  "$HOOKLINE" -c "$CONFIG_FILE" show-prompt "$eml" \
    > "$OUT_DIR/${base}_show_prompt_redacted.txt"
done

# Capture unredacted show-prompt on 01 and 02 for redaction comparison
HOOKLINE_LLM__REDACTION=never "$HOOKLINE" -c "$CONFIG_FILE" show-prompt \
  "$FIXTURES_DIR/01_homoglyph_phish.eml" \
  > "$OUT_DIR/01_homoglyph_phish_show_prompt_unredacted.txt"
HOOKLINE_LLM__REDACTION=never "$HOOKLINE" -c "$CONFIG_FILE" show-prompt \
  "$FIXTURES_DIR/02_ceo_wire_bec.eml" \
  > "$OUT_DIR/02_ceo_wire_bec_show_prompt_unredacted.txt"

"$VENV_DIR/bin/python" - "$OUT_DIR" <<'PYEOF'
import csv
import json
import pathlib
import sys

out_dir = pathlib.Path(sys.argv[1])
timings = {}
with (out_dir / "timings.csv").open() as f:
    for row in csv.DictReader(f):
        timings.setdefault(row["fixture"], {})[row["mode"]] = float(row["wall_seconds"])

fixtures = [
    "01_homoglyph_phish",
    "02_ceo_wire_bec",
    "03_benign_netops_maint",
]

summary_data = {"fixtures": {}, "timings": timings}
lines = []
lines.append("Hookline Offline SOC Triage Summary")
lines.append("=" * 78)
lines.append(
    f"{'Fixture':<26} {'Mode':<11} {'Score':>6} {'Verdict':<13} {'AI_Lik':>6} {'Red':>4} {'Sec':>7}"
)
lines.append("-" * 78)

for base in fixtures:
    h_doc = json.loads((out_dir / f"{base}_heuristics.json").read_text())
    a_doc = json.loads((out_dir / f"{base}_ai.json").read_text())

    def extract(doc):
        verdict_obj = doc.get("verdict") or {}
        ai = doc.get("ai") or {}
        assessment = ai.get("assessment") or {}
        indicators = [
            f"{i.get('type')}({i.get('severity')})"
            for i in doc.get("indicators", [])
            if isinstance(i, dict)
        ]
        return {
            "score": verdict_obj.get("score"),
            "verdict": verdict_obj.get("label"),
            "mode": verdict_obj.get("mode"),
            "ai_status": ai.get("status"),
            "ai_redacted": ai.get("redacted"),
            "ai_duration_ms": ai.get("duration_ms"),
            "ai_likelihood": assessment.get("phishing_likelihood") if isinstance(assessment, dict) else None,
            "ai_attack_type": assessment.get("attack_type") if isinstance(assessment, dict) else None,
            "ai_explanation": assessment.get("explanation") if isinstance(assessment, dict) else None,
            "indicators": indicators,
        }

    h = extract(h_doc)
    a = extract(a_doc)
    summary_data["fixtures"][base] = {"heuristics": h, "ai": a}

    ht = timings.get(base, {}).get("heuristics", 0.0)
    at = timings.get(base, {}).get("ai", 0.0)
    lines.append(
        f"{base:<26} {'heuristics':<11} {str(h['score']):>6} {str(h['verdict']):<13} {'-':>6} {'-':>4} {ht:>7.2f}"
    )
    red_flag = "yes" if a["ai_redacted"] else "no"
    lines.append(
        f"{base:<26} {'ollama_ai':<11} {str(a['score']):>6} {str(a['verdict']):<13} {str(a['ai_likelihood']):>6} {red_flag:>4} {at:>7.2f}"
    )

lines.append("-" * 78)
(out_dir / "timings.json").write_text(json.dumps(summary_data, indent=2) + "\n")
(out_dir / "summary.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
PYEOF

echo "=== Done. Outputs saved in $OUT_DIR ==="
