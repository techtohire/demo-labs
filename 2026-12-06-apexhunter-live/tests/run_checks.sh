#!/usr/bin/env bash
set -euo pipefail

LAB_ROOT="${LAB_ROOT:-$HOME/swarm-apexhunter}"
VENV_DIR="${VENV_DIR:-$LAB_ROOT/venv}"
DATA_DIR="${DATA_DIR:-$LAB_ROOT/data}"
EVIDENCE_DIR="${EVIDENCE_DIR:-$LAB_ROOT/evidence}"
PATCH_DIR="${PATCH_DIR:-$LAB_ROOT/patches}"
REPO_DIR="${REPO_DIR:-$LAB_ROOT/ApexHunter}"
PYTHON_BIN="${VENV_DIR}/bin/python"

if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="python3"
fi

echo "=== ApexHunter Lab Automated Verification ==="

# 1. Synthetic dataset hygiene: RFC 5737 IPs only, .test/.example domains only, zero drive letters
echo "[CHECK 1] Synthetic dataset RFC 5737 IPs, .test/.example domains, zero drive letters..."
"$PYTHON_BIN" - "$DATA_DIR" <<'PY'
import csv
import ipaddress
import re
import sys
from pathlib import Path

data_dir = Path(sys.argv[1])
rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
ip_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
drive_re = re.compile(r"(?:^|[\s\"'(=])[A-Za-z]:[\\/]")
domain_cols = {"src_host", "dst_host", "host", "query"}

errors = []
file_count = 0
for subset in ("clean", "incident"):
    sub_dir = data_dir / subset
    if not sub_dir.is_dir():
        errors.append(f"Missing dataset directory: {sub_dir}")
        continue
    for csv_path in sorted(sub_dir.glob("*.csv")):
        file_count += 1
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row_num, row in enumerate(reader, start=2):
                for col, val in row.items():
                    if not val:
                        continue
                    if drive_re.search(val):
                        errors.append(f"{csv_path.name}:{row_num} col={col} contains drive letter: {val!r}")
                    for ip_str in ip_re.findall(val):
                        try:
                            ip_obj = ipaddress.ip_address(ip_str)
                        except ValueError:
                            continue
                        if not any(ip_obj in net for net in rfc5737):
                            errors.append(f"{csv_path.name}:{row_num} col={col} non-RFC5737 IP: {ip_str}")
                    if col in domain_cols and "." in val:
                        if not (val.endswith(".example") or val.endswith(".test")):
                            errors.append(f"{csv_path.name}:{row_num} col={col} non-.example/.test domain: {val}")

if file_count < 8:
    errors.append(f"Expected 8 CSV files across clean/ and incident/, found {file_count}")

if errors:
    for err in errors[:20]:
        print(f"  FAIL: {err}", file=sys.stderr)
    sys.exit(1)
print(f"  PASS: Checked {file_count} CSV files (RFC 5737 IPs only, .test/.example domains only, zero drive letters).")
PY

# 2. Incident report verification (JSON + Markdown)
echo "[CHECK 2] Incident JSON and Markdown reports..."
"$PYTHON_BIN" - "$EVIDENCE_DIR/beacon_to_breach.json" "$EVIDENCE_DIR/beacon_to_breach.md" <<'PY'
import json
import sys
from pathlib import Path

json_path = Path(sys.argv[1])
md_path = Path(sys.argv[2])

for p in (json_path, md_path):
    if not p.is_file() or p.stat().st_size == 0:
        print(f"  FAIL: Missing or empty file: {p}", file=sys.stderr)
        sys.exit(1)

data = json.loads(json_path.read_text(encoding="utf-8"))
results = {r["step_id"]: r for r in data.get("results", [])}

expected = {
    "step1_c2_beaconing": 1,
    "step2_initial_access_office_ps": 1,
    "step3_credential_dump": 2,
    "step4_lateral_movement_pth": 4,
}
for step_id, exp_hits in expected.items():
    if step_id not in results:
        print(f"  FAIL: Missing step {step_id} in incident JSON", file=sys.stderr)
        sys.exit(1)
    actual = results[step_id].get("hits_count")
    if actual != exp_hits:
        print(f"  FAIL: {step_id} hits_count={actual}, expected {exp_hits}", file=sys.stderr)
        sys.exit(1)

# Verify TI enrichment on step 1
step1_hits = results["step1_c2_beaconing"].get("hits", [])
if not step1_hits or "_enrichment" not in step1_hits[0]:
    print("  FAIL: step1_c2_beaconing hit missing TI _enrichment", file=sys.stderr)
    sys.exit(1)

# Verify agentic step 5 executed and produced output
step5 = results.get("step5_agentic_post_compromise")
if not step5:
    print("  FAIL: Missing agentic step5_agentic_post_compromise in incident JSON", file=sys.stderr)
    sys.exit(1)
if step5.get("hits_count", 0) <= 0:
    print(f"  FAIL: step5_agentic_post_compromise returned {step5.get('hits_count')} hits (expected > 0)", file=sys.stderr)
    sys.exit(1)
analysis = step5.get("llm_analysis")
if not isinstance(analysis, dict) or "error" in analysis or not analysis.get("summary"):
    print(f"  FAIL: step5_agentic_post_compromise missing valid llm_analysis: {analysis}", file=sys.stderr)
    sys.exit(1)

# Verify Markdown report contains ATT&CK Navigator JSON and Mermaid diagram
md_text = md_path.read_text(encoding="utf-8")
for marker in ('"techniqueID"', '"navigator"', "```mermaid", "graph TD"):
    if marker not in md_text:
        print(f"  FAIL: Incident Markdown missing expected marker: {marker}", file=sys.stderr)
        sys.exit(1)

print(
    "  PASS: Incident JSON & Markdown verified "
    f"(step1={results['step1_c2_beaconing']['hits_count']}, "
    f"step2={results['step2_initial_access_office_ps']['hits_count']}, "
    f"step3={results['step3_credential_dump']['hits_count']}, "
    f"step4={results['step4_lateral_movement_pth']['hits_count']}, "
    f"step5_agentic={step5['hits_count']})."
)
PY

# 3. Clean baseline verification (JSON + Markdown, 0 hits on all 4 deterministic steps)
echo "[CHECK 3] Clean-baseline JSON and Markdown reports..."
"$PYTHON_BIN" - "$EVIDENCE_DIR/clean_baseline.json" "$EVIDENCE_DIR/clean_baseline.md" <<'PY'
import json
import sys
from pathlib import Path

json_path = Path(sys.argv[1])
md_path = Path(sys.argv[2])

for p in (json_path, md_path):
    if not p.is_file() or p.stat().st_size == 0:
        print(f"  FAIL: Missing or empty file: {p}", file=sys.stderr)
        sys.exit(1)

data = json.loads(json_path.read_text(encoding="utf-8"))
results = {r["step_id"]: r for r in data.get("results", [])}

expected_steps = [
    "step1_c2_beaconing",
    "step2_initial_access_office_ps",
    "step3_credential_dump",
    "step4_lateral_movement_pth",
]
for step_id in expected_steps:
    if step_id not in results:
        print(f"  FAIL: Missing step {step_id} in clean_baseline JSON", file=sys.stderr)
        sys.exit(1)
    actual = results[step_id].get("hits_count")
    if actual != 0:
        print(f"  FAIL: Clean baseline {step_id} hits_count={actual}, expected 0", file=sys.stderr)
        sys.exit(1)

print("  PASS: Clean-baseline JSON & Markdown verified (0 hits across all 4 deterministic SQL steps).")
PY

# 4. Patch check against clean upstream checkout
echo "[CHECK 4] Checking patches with git apply --check on clean checkout..."
if [[ ! -d "$PATCH_DIR" ]]; then
  echo "  FAIL: Patch directory not found at $PATCH_DIR" >&2
  exit 1
fi
if [[ ! -d "$REPO_DIR/.git" ]]; then
  echo "  FAIL: Git repository not found at $REPO_DIR" >&2
  exit 1
fi

TMP_CLONE=$(mktemp -d)
trap 'rm -rf "$TMP_CLONE"' EXIT
git clone --quiet "$REPO_DIR" "$TMP_CLONE/ApexHunter"
PATCH_COUNT=0
for patch_file in "$PATCH_DIR"/*.patch; do
  [[ -e "$patch_file" ]] || continue
  PATCH_COUNT=$((PATCH_COUNT + 1))
  git -C "$TMP_CLONE/ApexHunter" apply --check "$patch_file"
  echo "  PASS: $(basename "$patch_file") applies cleanly"
done

if [[ "$PATCH_COUNT" -eq 0 ]]; then
  echo "  FAIL: No .patch files found in $PATCH_DIR" >&2
  exit 1
fi

echo "=== ALL CHECKS PASSED ==="
