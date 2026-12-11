#!/usr/bin/env bash
set -euo pipefail

# End-to-end Goose CLI + local Ollama qwen3:8b NetOps subnet auditor demo.
# Runs locally inside the Ubuntu 24.04 lab vee em, binding only to 127.0.0.1.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# shellcheck source=lab/versions.env
source "$SCRIPT_DIR/versions.env"

WORKDIR="${1:-${PWD}/goose-demo-work}"
OUT_DIR="${WORKDIR}/logs"
mkdir -p "$WORKDIR/testdata" "$OUT_DIR"

export PATH="$HOME/.local/bin:$PATH"
export OLLAMA_HOST
export GOOSE_THINKING_EFFORT

echo "=== 1. Check prerequisites ==="
if ! command -v bzip2 >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq bzip2
fi

curl -fsSL "${OLLAMA_HOST}/api/tags" | grep -q "${OLLAMA_MODEL}" || {
  echo "Error: Ollama model ${OLLAMA_MODEL} not available at ${OLLAMA_HOST}" >&2
  exit 1
}

echo "=== 2. Install pinned Goose CLI (${GOOSE_VERSION}) ==="
if ! command -v goose >/dev/null 2>&1 || [ "$(goose --version | xargs)" != "${GOOSE_CLI_VERSION}" ]; then
  curl -fsSL "${GOOSE_INSTALL_SCRIPT_URL}" | CONFIGURE=false GOOSE_VERSION="${GOOSE_VERSION}" bash
fi
goose --version | tee "${OUT_DIR}/goose_version.log"

echo "=== 3. Configure Goose for local Ollama (${OLLAMA_HOST}, ${OLLAMA_MODEL}) ==="
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/goose"
mkdir -p "$CONFIG_DIR"
cp "${SCRIPT_DIR}/config.yaml.template" "${CONFIG_DIR}/config.yaml"

echo "=== 4. Stage RFC 5737 test fixtures ==="
cp "${REPO_ROOT}/testdata/inventory_clean.json" "${WORKDIR}/testdata/"
cp "${REPO_ROOT}/testdata/inventory_risky.json" "${WORKDIR}/testdata/"

cd "$WORKDIR"

echo "=== 5. Headless Goose build (V1) ==="
PROMPT1='Create subnet_auditor.py using only Python 3 standard library (json, ipaddress, sys). It takes one CLI arg: path to a JSON file with key "subnets" containing objects with keys: id, site, vlan, role, cidr, gateway, device. Check for overlapping IPv4 CIDRs and duplicate (site, vlan) entries. Print a concise plain-text report listing each finding and a summary count. Exit 0 if clean, exit 1 if any issues are found. Write subnet_auditor.py and reply DONE.'

t0=$(date +%s.%N)
goose run \
  --no-profile \
  --with-builtin developer \
  --no-session \
  --max-turns 5 \
  --max-tool-repetitions 2 \
  --stats \
  -t "$PROMPT1" 2>&1 | tee "${OUT_DIR}/goose_build.log"
t1=$(date +%s.%N)
python3 -c "print(f'BUILD_WALL_SECONDS={float(\"$t1\")-float(\"$t0\"):.2f}')" | tee "${OUT_DIR}/build_time.txt"

echo "=== 6. Test V1 on clean and risky fixtures ==="
set +e
python3 subnet_auditor.py testdata/inventory_clean.json 2>&1 | tee "${OUT_DIR}/test_clean_v1.log"
rc_clean_v1=${PIPESTATUS[0]}
python3 subnet_auditor.py testdata/inventory_risky.json 2>&1 | tee "${OUT_DIR}/test_risky_v1.log"
rc_risky_v1=${PIPESTATUS[0]}
set -e
echo "V1 exit codes: clean=${rc_clean_v1}, risky=${rc_risky_v1}"

echo "=== 7. Headless Goose repair (handle invalid & host-bits-set CIDRs without aborting) ==="
PROMPT2='Testing subnet_auditor.py on testdata/inventory_risky.json aborted early on the invalid CIDR and missed overlaps, duplicates, and host-bits-set CIDRs. Overwrite subnet_auditor.py using the write tool (do not use edit). Keep Python 3 standard library only (json, ipaddress, sys). Read the JSON path from sys.argv[1] (key "subnets", entries with id, site, vlan, role, cidr, gateway, device). Implement: (1) Try ipaddress.IPv4Network(cidr, strict=True); if ValueError, try ipaddress.IPv4Network(cidr, strict=False) — if that succeeds, record host-bits-set (id, original cidr, normalized str(net)) and include (id, net) in overlap checks; if strict=False also raises ValueError, record invalid CIDR (id, cidr) and continue without exiting early. (2) Track seen_site_vlan = set() and duplicate_site_vlan = set() for duplicate (site, vlan) pairs. (3) Check all pairwise overlaps with net1.overlaps(net2). (4) Print counts and details for Invalid CIDRs, Host bits set CIDRs, Duplicate (site, vlan) pairs, and Overlapping CIDRs. Exit 0 if all four counts are 0, else exit 1. Write subnet_auditor.py and reply DONE.'

t0=$(date +%s.%N)
goose run \
  --no-profile \
  --with-builtin developer \
  --no-session \
  --max-turns 4 \
  --max-tool-repetitions 2 \
  --stats \
  -t "$PROMPT2" 2>&1 | tee "${OUT_DIR}/goose_repair.log"
t1=$(date +%s.%N)
python3 -c "print(f'REPAIR_WALL_SECONDS={float(\"$t1\")-float(\"$t0\"):.2f}')" | tee "${OUT_DIR}/repair_time.txt"

echo "=== 8. Test repaired auditor on clean and risky fixtures ==="
set +e
python3 subnet_auditor.py testdata/inventory_clean.json 2>&1 | tee "${OUT_DIR}/test_clean_final.log"
rc_clean_final=${PIPESTATUS[0]}
python3 subnet_auditor.py testdata/inventory_risky.json 2>&1 | tee "${OUT_DIR}/test_risky_final.log"
rc_risky_final=${PIPESTATUS[0]}
set -e
echo "Final exit codes: clean=${rc_clean_final}, risky=${rc_risky_final}"
test "${rc_clean_final}" -eq 0
test "${rc_risky_final}" -ne 0
echo "Demo complete."
