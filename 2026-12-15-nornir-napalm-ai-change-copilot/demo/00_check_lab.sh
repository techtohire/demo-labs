#!/usr/bin/env bash
# Step 0: Verify live lab connectivity, baseline OSPF/BGP, NAPALM getters, and LLM health (redacted).
# Run inside ctrl at ~/copilot-lab:  bash demo/00_check_lab.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_demo_lib.sh
source "$SCRIPT_DIR/_demo_lib.sh"

require_ctrl_env

banner "00. LAB BASELINE, NAPALM & LLM HEALTH CHECK"

note "Checking control node identity and pinned Nornir/NAPALM stack..."
run_cmd "hostname && ip -4 -br addr show eth1"
run_cmd "$VENV_PY -c 'from importlib.metadata import version; print({p: version(p) for p in [\"nornir\", \"nornir_napalm\", \"napalm\", \"napalm-vyos\"]})'"

pause_step

note "Checking management LAN reachability across ovs-sw1 (10.10.0.0/24)..."
run_cmd "for ip in 10.10.0.11 10.10.0.12 10.10.0.13 10.10.0.14; do ping -c 1 -W 2 \"\$ip\" >/dev/null && echo \"\$ip REACHABLE\"; done"

pause_step

note "Verifying baseline OSPF Area 0 and eBGP sessions on vyos-r1 and vyos-r2..."
run_cmd "$VENV_PY devices/apply_configs.py --verify-only"

pause_step

note "Verifying real NAPALM (napalm-vyos) facts, interfaces, BGP neighbors, ping, and dry-run..."
run_cmd "$VENV_PY devices/check_napalm.py --read-only"

pause_step

note "Verifying local qwen4-35b-a3b endpoint health (URL and API key strictly redacted)..."
run_cmd "$VENV_PY copilot/copilot.py --health-check"

pass_msg "Lab baseline, NAPALM stack, and local LLM health checks all passed."
