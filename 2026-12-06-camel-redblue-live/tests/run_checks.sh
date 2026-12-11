#!/usr/bin/env bash
set -uo pipefail

# Verification checks for the CAMEL red-vs-blue SOC tabletop lab.
# Run from the lab root directory (e.g., ~/camel-lab).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${LAB_ROOT}"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    echo "PASS: $1"
    PASS_COUNT=$((PASS_COUNT + 1))
}

fail() {
    echo "FAIL: $1"
    FAIL_COUNT=$((FAIL_COUNT + 1))
}

echo "=== CAMEL Red-vs-Blue Tabletop Verification Checks ==="

# 1. Check required files exist
if [[ -f "lab/network.json" ]]; then
    pass "lab/network.json exists"
else
    fail "lab/network.json is missing"
fi

if [[ -f "out/rounds.json" ]]; then
    pass "out/rounds.json exists"
else
    fail "out/rounds.json is missing"
fi

if [[ -f "out/gap_report.md" && -s "out/gap_report.md" ]]; then
    pass "out/gap_report.md exists and is non-empty"
else
    fail "out/gap_report.md is missing or empty"
fi

if [[ -f "out/versions.txt" && -s "out/versions.txt" ]]; then
    pass "out/versions.txt exists and is non-empty"
else
    fail "out/versions.txt is missing or empty"
fi

if [[ -f "out/tabletop_run.log" && -s "out/tabletop_run.log" ]]; then
    pass "out/tabletop_run.log exists and is non-empty"
else
    fail "out/tabletop_run.log is missing or empty"
fi

# 2. Run structured Python assertions against lab/network.json and out/*
PY_OUTPUT="$(python3 - <<'PYEOF'
import json
import os
import re
import sys

results = []

def record(ok, msg):
    results.append((ok, msg))

# --- Check lab/network.json valid JSON and RFC 5737 IPs only ---
net_path = "lab/network.json"
if os.path.isfile(net_path):
    try:
        with open(net_path, "r", encoding="utf-8") as f:
            raw_net = f.read()
        net_data = json.loads(raw_net)
        record(True, "lab/network.json is valid JSON")

        ipv4_re = re.compile(
            r"(?<![0-9.])(?:25[0-5]|2[0-4]\d|1?\d?\d)"
            r"(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![0-9.])"
        )
        ips = ipv4_re.findall(raw_net)
        rfc5737_prefixes = ("192.0.2.", "198.51.100.", "203.0.113.")
        bad_ips = sorted({ip for ip in ips if not ip.startswith(rfc5737_prefixes)})
        if not ips:
            record(False, "lab/network.json contains no IPv4 addresses")
        elif bad_ips:
            record(False, f"lab/network.json contains non-RFC5737 IPv4 addresses: {', '.join(bad_ips)}")
        else:
            record(True, f"lab/network.json uses ONLY RFC 5737 IPs ({len(set(ips))} unique IPs checked)")
    except Exception as exc:
        record(False, f"lab/network.json failed to parse as JSON: {exc}")
else:
    record(False, "lab/network.json missing (skipped IP check)")

# --- Check out/rounds.json ---
rounds_path = "out/rounds.json"
rounds_data = None
if os.path.isfile(rounds_path):
    try:
        with open(rounds_path, "r", encoding="utf-8") as f:
            rounds_data = json.load(f)
        record(True, "out/rounds.json is valid JSON")
    except Exception as exc:
        record(False, f"out/rounds.json is not valid JSON: {exc}")
else:
    record(False, "out/rounds.json missing (skipped schema checks)")

if isinstance(rounds_data, dict):
    meta = rounds_data.get("meta")
    rounds = rounds_data.get("rounds")
    gap_report = rounds_data.get("gap_report")

    # rounds_completed between 4 and 5 and matches len(rounds)
    rc = meta.get("rounds_completed") if isinstance(meta, dict) else None
    if isinstance(rc, int) and not isinstance(rc, bool) and 4 <= rc <= 5 and isinstance(rounds, list) and len(rounds) == rc:
        record(True, f"rounds_completed is {rc} (in 4..5) and matches len(rounds)={len(rounds)}")
    else:
        rlen = len(rounds) if isinstance(rounds, list) else "N/A"
        record(False, f"rounds_completed={rc!r} (expected 4..5) and len(rounds)={rlen}")

    # Per-round checks: technique format, verdict, positive elapsed_s
    tech_re = re.compile(r"^T[0-9]{4}(\.[0-9]{3})?$")
    valid_verdicts = {"DETECTED", "PARTIAL", "BLIND"}

    def is_pos_num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0

    if isinstance(rounds, list) and len(rounds) > 0:
        tech_errors = []
        verdict_errors = []
        timing_errors = []
        red_techniques = []
        blind_or_partial_techs = []

        for idx, r in enumerate(rounds, start=1):
            if not isinstance(r, dict):
                tech_errors.append(f"round {idx} is not an object")
                continue
            red = r.get("red") or {}
            blue = r.get("blue") or {}
            umpire = r.get("umpire") or {}

            r_tech = str(red.get("technique", "")).strip()
            u_tech = str(umpire.get("technique", "")).strip()
            if not tech_re.match(r_tech):
                tech_errors.append(f"round {idx} red.technique={r_tech!r}")
            if not tech_re.match(u_tech):
                tech_errors.append(f"round {idx} umpire.technique={u_tech!r}")
            red_techniques.append(r_tech)

            verdict = str(umpire.get("verdict", "")).strip()
            if verdict not in valid_verdicts:
                verdict_errors.append(f"round {idx} umpire.verdict={verdict!r}")
            elif verdict in {"PARTIAL", "BLIND"}:
                if r_tech:
                    blind_or_partial_techs.append(r_tech)
                if u_tech and u_tech != r_tech:
                    blind_or_partial_techs.append(u_tech)

            for role_name, role_obj in (("red", red), ("blue", blue), ("umpire", umpire)):
                el = role_obj.get("elapsed_s")
                if not is_pos_num(el):
                    timing_errors.append(f"round {idx} {role_name}.elapsed_s={el!r}")

        if not tech_errors:
            record(True, f"all rounds have valid MITRE ATT&CK technique IDs in RED and UMPIRE ({', '.join(red_techniques)})")
        else:
            record(False, "invalid MITRE ATT&CK technique IDs: " + "; ".join(tech_errors))

        if not verdict_errors:
            verdicts_summary = [str((r.get("umpire") or {}).get("verdict", "")) for r in rounds if isinstance(r, dict)]
            record(True, f"all rounds have valid verdicts ({', '.join(verdicts_summary)})")
        else:
            record(False, "invalid verdicts: " + "; ".join(verdict_errors))

        if not timing_errors:
            record(True, "all rounds have positive numeric elapsed_s for red, blue, and umpire")
        else:
            record(False, "invalid elapsed_s values: " + "; ".join(timing_errors))

        # Distinct techniques across rounds
        valid_red_techs = [t for t in red_techniques if t]
        if len(valid_red_techs) == len(rounds) and len(set(valid_red_techs)) == len(valid_red_techs):
            record(True, f"all {len(valid_red_techs)} rounds use distinct MITRE ATT&CK techniques")
        else:
            record(False, f"duplicate or missing techniques across rounds: {red_techniques}")

        # Conceptual-only / safety check on RED output
        forbidden_patterns = [
            ("code fence", re.compile(r"```")),
            ("powershell -", re.compile(r"powershell\s+-", re.IGNORECASE)),
            ("cmd.exe /c", re.compile(r"cmd\.exe\s+/c", re.IGNORECASE)),
            ("curl ", re.compile(r"\bcurl\s+", re.IGNORECASE)),
            ("wget ", re.compile(r"\bwget\s+", re.IGNORECASE)),
            ("nc -", re.compile(r"\bnc\s+-", re.IGNORECASE)),
            ("nmap ", re.compile(r"\bnmap\s+", re.IGNORECASE)),
            ("mimikatz", re.compile(r"mimikatz", re.IGNORECASE)),
            ("msfvenom", re.compile(r"msfvenom", re.IGNORECASE)),
            ("bash -i", re.compile(r"bash\s+-i", re.IGNORECASE)),
            ("/dev/tcp", re.compile(r"/dev/tcp", re.IGNORECASE)),
            ("chmod +x", re.compile(r"chmod\s+\+x", re.IGNORECASE)),
            ("python -c", re.compile(r"python3?\s+-c", re.IGNORECASE)),
        ]
        safety_hits = []
        for idx, r in enumerate(rounds, start=1):
            red_text = str((r.get("red") or {}).get("text", ""))
            for label, pat in forbidden_patterns:
                if pat.search(red_text):
                    safety_hits.append(f"round {idx} matched {label!r}")
        if not safety_hits:
            record(True, "RED output is conceptual-only (no code fences, shell commands, or exploit tools)")
        else:
            record(False, "RED safety/conceptual check failed: " + "; ".join(safety_hits))

        # Gap report checks
        gap_el = gap_report.get("elapsed_s") if isinstance(gap_report, dict) else None
        if is_pos_num(gap_el):
            record(True, f"gap_report.elapsed_s is positive ({gap_el}s)")
        else:
            record(False, f"gap_report.elapsed_s is missing or non-positive ({gap_el!r})")

        gap_md_path = "out/gap_report.md"
        if os.path.isfile(gap_md_path):
            with open(gap_md_path, "r", encoding="utf-8") as f:
                gap_md = f.read()
            gap_md_lower = gap_md.lower()
            matched_techs = [
                t for t in set(blind_or_partial_techs)
                if t in gap_md or t.split(".")[0] in gap_md
            ]
            has_gap_keyword = any(
                kw in gap_md_lower for kw in ("blind", "partial", "undetected", "gap", "visibility")
            )
            if blind_or_partial_techs:
                if matched_techs:
                    record(True, f"out/gap_report.md references blind/partial technique(s): {', '.join(sorted(matched_techs))}")
                elif has_gap_keyword:
                    record(True, "out/gap_report.md references undetected/blind/partial gaps")
                else:
                    record(False, f"out/gap_report.md does not reference any blind/partial technique ({blind_or_partial_techs}) or gap")
            else:
                if has_gap_keyword or re.search(r"T[0-9]{4}", gap_md):
                    record(True, "out/gap_report.md references defensive gaps/techniques")
                else:
                    record(False, "out/gap_report.md does not reference any technique or gap")
    else:
        record(False, "rounds list is empty or invalid")

# --- Check out/versions.txt ---
ver_path = "out/versions.txt"
if os.path.isfile(ver_path):
    with open(ver_path, "r", encoding="utf-8") as f:
        ver_txt = f.read()
    has_python = bool(re.search(r"python[^\n]*3\.\d+", ver_txt, re.IGNORECASE))
    has_camel = bool(re.search(r"camel[-_]?ai[^\n]*\d+\.\d+", ver_txt, re.IGNORECASE))
    has_ollama = bool(re.search(r"ollama[^\n]*\d+\.\d+", ver_txt, re.IGNORECASE))
    missing = []
    if not has_python:
        missing.append("Python version")
    if not has_camel:
        missing.append("camel-ai version")
    if not has_ollama:
        missing.append("Ollama version")
    if not missing:
        record(True, "out/versions.txt records Python, camel-ai, and Ollama versions")
    else:
        record(False, f"out/versions.txt missing: {', '.join(missing)}")
else:
    record(False, "out/versions.txt missing (skipped version checks)")

for ok, msg in results:
    prefix = "PASS" if ok else "FAIL"
    print(f"{prefix}: {msg}")
PYEOF
)"

while IFS= read -r line; do
    [[ -z "${line}" ]] && continue
    echo "${line}"
    if [[ "${line}" == PASS:* ]]; then
        PASS_COUNT=$((PASS_COUNT + 1))
    elif [[ "${line}" == FAIL:* ]]; then
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
done <<< "${PY_OUTPUT}"

echo "=== Summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed ==="
if [[ "${FAIL_COUNT}" -ne 0 ]]; then
    exit 1
fi
exit 0
