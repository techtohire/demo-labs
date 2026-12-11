#!/usr/bin/env bash
# Hands-on verification suite for the OpenAnt + Ollama (qwen3:8b) NetOps live lab.
# Runs inside the Ubuntu 24.04 lab VM against $LAB_DIR (default: $HOME/swarm-ant).
set -euo pipefail

LAB_DIR="${LAB_DIR:-$HOME/swarm-ant}"
OUT_DIR="$LAB_DIR/out"
VENV_PY="$LAB_DIR/venv/bin/python"

PASS=0
FAIL=0

pass() {
    PASS=$((PASS + 1))
    printf '[PASS] %s\n' "$1"
}

fail() {
    FAIL=$((FAIL + 1))
    printf '[FAIL] %s\n' "$1" >&2
}

run_check() {
    local label="$1"
    shift
    if "$@"; then
        pass "$label"
    else
        fail "$label"
    fi
}

echo "=== OpenAnt Live-Lab Verification Suite ==="
echo "LAB_DIR=$LAB_DIR"
echo

# 1. Directory & isolation checks
run_check "LAB_DIR exists ($LAB_DIR)" test -d "$LAB_DIR"
run_check "Legacy ~/openant-lab does NOT exist" test ! -e "$HOME/openant-lab"
run_check "Venv python exists" test -x "$VENV_PY"

# 2. Recorded versions & pinned upstream commit
check_versions_file() {
    local vf="$OUT_DIR/versions.txt"
    test -f "$vf" || return 1
    grep -q "openant_commit=22c2003a1cc181a4a564ce55aba575f1a77afb85" "$vf" || return 1
    grep -q "Python 3\.12" "$vf" || return 1
    grep -q "Name: Flask" "$vf" || return 1
    grep -qi "ollama" "$vf" || return 1
    grep -q "qwen3:8b" "$vf" || return 1
}
run_check "out/versions.txt records pinned commit, Python 3.12, Flask, ollama, qwen3:8b" check_versions_file

check_openant_pkg_version() {
    local ver
    ver="$("$VENV_PY" -c "import importlib.metadata; print(importlib.metadata.version('openant'))")"
    test "$ver" = "0.1.0"
}
run_check "Installed openant package version in venv is 0.1.0" check_openant_pkg_version

check_openant_git_head() {
    local head
    head="$(git -C "$LAB_DIR/src/OpenAnt" rev-parse HEAD)"
    test "$head" = "22c2003a1cc181a4a564ce55aba575f1a77afb85"
}
run_check "src/OpenAnt git HEAD matches 22c2003a1cc181a4a564ce55aba575f1a77afb85" check_openant_git_head

# 3. Strict 127.0.0.1 loopback binding checks
check_loopback_configs() {
    "$VENV_PY" - "$LAB_DIR/lab" <<'PY'
import pathlib, re, sys

lab = pathlib.Path(sys.argv[1])
bad_bind = re.compile(r'0\.0\.0\.0|::\]|host\s*=\s*["\'](?!127\.0\.0\.1)[^"\']+["\']')
for p in sorted(lab.rglob("*")):
    if not p.is_file():
        continue
    text = p.read_text(encoding="utf-8", errors="ignore")
    if bad_bind.search(text):
        print(f"Non-loopback bind pattern in {p}", file=sys.stderr)
        sys.exit(1)

for rel in ("app_vuln/app.py", "app_fixed/app.py", "ollama_proxy.py", "pins.env", "openant_config.json"):
    fp = lab / rel
    if not fp.is_file():
        print(f"Missing expected lab file: {fp}", file=sys.stderr)
        sys.exit(1)
    if "127.0.0.1" not in fp.read_text(encoding="utf-8"):
        print(f"Expected 127.0.0.1 binding in {fp}", file=sys.stderr)
        sys.exit(1)
PY
}
run_check "All lab/ scripts and configs bind strictly to 127.0.0.1 (no 0.0.0.0 or public binds)" check_loopback_configs

check_listening_sockets() {
    if ! command -v ss >/dev/null 2>&1; then
        return 0
    fi
    local non_loop
    non_loop="$(ss -lntH | awk '$4 ~ /:(5050|11435)$/ && $4 !~ /^127\.0\.0\.1:/ {print}')"
    test -z "$non_loop"
}
run_check "No non-loopback listeners on lab ports 5050/11435" check_listening_sockets

# 4. Model timings JSONL assertions
check_model_timings() {
    "$VENV_PY" - "$OUT_DIR/model_timings.jsonl" <<'PY'
import json, pathlib, sys

p = pathlib.Path(sys.argv[1])
if not p.is_file():
    print("Missing model_timings.jsonl", file=sys.stderr)
    sys.exit(1)

lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
if not lines:
    print("model_timings.jsonl is empty", file=sys.stderr)
    sys.exit(1)

total_elapsed = 0.0
for idx, ln in enumerate(lines, 1):
    obj = json.loads(ln)
    if obj.get("status") != 200:
        print(f"Line {idx}: status={obj.get('status')} != 200", file=sys.stderr)
        sys.exit(1)
    elapsed = obj.get("elapsed_s")
    if not isinstance(elapsed, (int, float)) or elapsed <= 0:
        print(f"Line {idx}: invalid elapsed_s={elapsed}", file=sys.stderr)
        sys.exit(1)
    if obj.get("model") != "qwen3:8b":
        print(f"Line {idx}: model={obj.get('model')} != qwen3:8b", file=sys.stderr)
        sys.exit(1)
    total_elapsed += elapsed

print(f"  verified {len(lines)} calls, all HTTP 200, model=qwen3:8b, total_elapsed={total_elapsed:.1f}s")
PY
}
run_check "out/model_timings.jsonl has >0 valid JSON lines, all HTTP 200, elapsed_s > 0, model qwen3:8b" check_model_timings

# 5. Live HTTP smoke logs (vuln & fixed)
check_live_vuln_smoke() {
    "$VENV_PY" - "$OUT_DIR/live_vuln_smoke.txt" <<'PY'
import pathlib, re, sys

p = pathlib.Path(sys.argv[1])
if not p.is_file():
    sys.exit(1)
txt = p.read_text(encoding="utf-8")

sections = dict(re.findall(r"\[(\d+)\]([^\n]*\n.*?)(?=\n\[\d+\]|\Z)", txt, flags=re.S))
assert "1" in sections and '"count":1' in sections["1"] and "HTTP 200" in sections["1"], "benign /api/device failed"
assert "2" in sections and '"count":6' in sections["2"] and "HTTP 200" in sections["2"], "SQLi dump did not return 6 devices"
assert "3" in sections and "HTTP 200" in sections["3"], "benign /api/ping failed"
assert "4" in sections and "lab-marker-ok\\n" in sections["4"] and "HTTP 200" in sections["4"], "CMDi marker missing in output"
assert "5" in sections and "edge-fw-01.lab.test" in sections["5"] and "HTTP 200" in sections["5"], "benign /api/status failed"
assert "6" in sections and "invalid hostname" in sections["6"] and "HTTP 400" in sections["6"], "safe /api/status did not reject SQLi with HTTP 400"
PY
}
run_check "out/live_vuln_smoke.txt confirms SQLi (6 rows), CMDi (lab-marker-ok), and safe /api/status HTTP 400" check_live_vuln_smoke

check_live_fixed_smoke() {
    "$VENV_PY" - "$OUT_DIR/live_fixed_smoke.txt" <<'PY'
import pathlib, re, sys

p = pathlib.Path(sys.argv[1])
if not p.is_file():
    sys.exit(1)
txt = p.read_text(encoding="utf-8")

sections = dict(re.findall(r"\[(\d+)\]([^\n]*\n.*?)(?=\n\[\d+\]|\Z)", txt, flags=re.S))
assert "1" in sections and '"count":1' in sections["1"] and "HTTP 200" in sections["1"], "fixed benign /api/device failed"
assert "2" in sections and "invalid name parameter" in sections["2"] and "HTTP 400" in sections["2"], "fixed SQLi not blocked with HTTP 400"
assert "3" in sections and "HTTP 200" in sections["3"], "fixed benign /api/ping failed"
assert "4" in sections and "invalid host parameter" in sections["4"] and "HTTP 400" in sections["4"] and '"output"' not in sections["4"], "fixed CMDi not blocked with HTTP 400"
assert "5" in sections and "edge-fw-01.lab.test" in sections["5"] and "HTTP 200" in sections["5"], "fixed benign /api/status failed"
assert "6" in sections and "invalid hostname" in sections["6"] and "HTTP 400" in sections["6"], "fixed /api/status did not reject invalid input with HTTP 400"
PY
}
run_check "out/live_fixed_smoke.txt confirms SQLi & CMDi blocked with HTTP 400 while benign lookups return HTTP 200" check_live_fixed_smoke

# 6. Recorded OpenAnt scan outputs (scan_vuln)
check_scan_vuln() {
    "$VENV_PY" - "$OUT_DIR/scan_vuln" <<'PY'
import json, pathlib, sys

base = pathlib.Path(sys.argv[1])
for rel in ("results.json", "results_verified.json", "pipeline_output.json", "report/SUMMARY_REPORT.md"):
    fp = base / rel
    assert fp.is_file() and fp.stat().st_size > 0, f"missing or empty: {fp}"

s1 = json.loads((base / "results.json").read_text(encoding="utf-8"))
s1_by_route = {r["route_key"]: r for r in s1["results"]}
assert s1_by_route["app.py:api_ping"]["verdict"] == "VULNERABLE"
assert s1_by_route["app.py:api_ping"]["cwe_id"] == 78
assert s1_by_route["app.py:api_device"]["verdict"] == "VULNERABLE"
assert s1_by_route["app.py:api_device"]["cwe_id"] == 89
assert s1_by_route["app.py:api_status"]["verdict"] == "SAFE"

s2 = json.loads((base / "results_verified.json").read_text(encoding="utf-8"))
s2_by_route = {r["route_key"]: r for r in s2["results"]}
assert s2_by_route["app.py:api_ping"]["cwe_id"] == 78
assert s2_by_route["app.py:api_ping"]["verification"]["agree"] is True
assert s2_by_route["app.py:api_ping"]["verification"]["correct_finding"] == "vulnerable"
assert s2_by_route["app.py:api_device"]["cwe_id"] == 89
assert s2_by_route["app.py:api_device"]["verification"]["agree"] is True
assert s2_by_route["app.py:api_device"]["verification"]["correct_finding"] == "vulnerable"
assert s2_by_route["app.py:api_status"]["verdict"] == "SAFE"
assert s2_by_route["app.py:api_status"]["verification"]["agree"] is True
assert s2_by_route["app.py:api_status"]["verification"]["correct_finding"] == "safe"

pipe = json.loads((base / "pipeline_output.json").read_text(encoding="utf-8"))
found = {(f["location"]["function"], f["cwe_id"]) for f in pipe.get("findings", [])}
assert ("api_ping", 78) in found, f"api_ping CWE-78 missing from pipeline_output.json: {found}"
assert ("api_device", 89) in found, f"api_device CWE-89 missing from pipeline_output.json: {found}"
PY
}
run_check "out/scan_vuln JSON/report outputs confirm api_ping (CWE-78), api_device (CWE-89) detected & verified, api_status safe" check_scan_vuln

# 7. Recorded OpenAnt scan outputs (scan_fixed)
check_scan_fixed() {
    "$VENV_PY" - "$OUT_DIR/scan_fixed" <<'PY'
import json, pathlib, sys

base = pathlib.Path(sys.argv[1])
for rel in ("results.json", "results_verified.json", "pipeline_output.json", "report/SUMMARY_REPORT.md"):
    fp = base / rel
    assert fp.is_file() and fp.stat().st_size > 0, f"missing or empty: {fp}"

s1 = json.loads((base / "results.json").read_text(encoding="utf-8"))
s1_by_route = {r["route_key"]: r for r in s1["results"]}
assert s1_by_route["app.py:api_device"]["verdict"] == "PROTECTED", f"Stage 1 api_device={s1_by_route['app.py:api_device']['verdict']}"

s2 = json.loads((base / "results_verified.json").read_text(encoding="utf-8"))
s2_by_route = {r["route_key"]: r for r in s2["results"]}
assert s2_by_route["app.py:api_device"]["verdict"] == "PROTECTED", f"Stage 2 api_device={s2_by_route['app.py:api_device']['verdict']}"

pipe = json.loads((base / "pipeline_output.json").read_text(encoding="utf-8"))
assert isinstance(pipe.get("findings"), list)
PY
}
run_check "out/scan_fixed JSON/report outputs parse cleanly and confirm api_device is PROTECTED" check_scan_fixed

# 8. Live Python syntax, imports, and Flask test_client re-check (no LLM re-run)
check_python_syntax() {
    "$VENV_PY" -m py_compile \
        "$LAB_DIR/lab/app_vuln/app.py" \
        "$LAB_DIR/lab/app_fixed/app.py" \
        "$LAB_DIR/lab/ollama_proxy.py"
}
run_check "Python syntax check passes for app_vuln, app_fixed, and ollama_proxy" check_python_syntax

check_live_flask_clients() {
    "$VENV_PY" - "$LAB_DIR" <<'PY'
import importlib.util, os, pathlib, sys, tempfile

lab_dir = pathlib.Path(sys.argv[1])
devices_json = str(lab_dir / "testdata" / "devices.json")

def load_app(app_path: pathlib.Path, db_path: str):
    os.environ["NETOPS_DB_PATH"] = db_path
    os.environ["DEVICES_JSON"] = devices_json
    spec = importlib.util.spec_from_file_location(f"mod_{app_path.parent.name}", app_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.init_db()
    return mod.app.test_client()

with tempfile.TemporaryDirectory() as td:
    vc = load_app(lab_dir / "lab/app_vuln/app.py", os.path.join(td, "vuln.db"))
    assert vc.get("/api/device?name=core-rtr-01.lab.test").status_code == 200
    r_sqli = vc.get("/api/device?name=core-rtr-01.lab.test' OR '1'='1")
    assert r_sqli.status_code == 200 and r_sqli.get_json()["count"] == 6
    assert vc.get("/api/status?name=edge-fw-01.lab.test' OR '1'='1").status_code == 400

    fc = load_app(lab_dir / "lab/app_fixed/app.py", os.path.join(td, "fixed.db"))
    assert fc.get("/api/device?name=core-rtr-01.lab.test").status_code == 200
    assert fc.get("/api/device?name=core-rtr-01.lab.test' OR '1'='1").status_code == 400
    assert fc.get("/api/ping?host=127.0.0.1; echo lab-marker-ok").status_code == 400
    assert fc.get("/api/status?name=edge-fw-01.lab.test").status_code == 200
PY
}
run_check "Live Flask test_client re-check passes for both app_vuln and app_fixed" check_live_flask_clients

# 9. Testdata & hygiene checks (no host IPs, drive letters, secrets, or vendored upstream code)
check_hygiene() {
    "$VENV_PY" - "$LAB_DIR" <<'PY'
import json, pathlib, re, sys

lab_dir = pathlib.Path(sys.argv[1])

# Validate testdata JSON fixtures
dev = json.loads((lab_dir / "testdata/devices.json").read_text(encoding="utf-8"))
assert len(dev.get("devices", [])) == 6, "Expected 6 devices in testdata/devices.json"
q = json.loads((lab_dir / "testdata/sample_queries.json").read_text(encoding="utf-8"))
assert len(q.get("queries", [])) == 6, "Expected 6 queries in testdata/sample_queries.json"

# Ensure no vendored OpenAnt upstream inside lab/
assert not (lab_dir / "lab" / "OpenAnt").exists(), "Vendored OpenAnt found under lab/"

patterns = {
    "windows_drive_letter": re.compile(r"(?<![A-Za-z])[A-Za-z]:\\"),
    "private_key": re.compile(r"BEGIN [A-Z0-9 ]*PRIVATE KEY"),
    "secret_token": re.compile(r"\b(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"),
    "rfc1918_ip": re.compile(r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"),
}

for sub in ("lab", "testdata"):
    for p in sorted((lab_dir / sub).rglob("*")):
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for name, pat in patterns.items():
            m = pat.search(txt)
            if m:
                print(f"Hygiene violation ({name}) in {p}: {m.group(0)}", file=sys.stderr)
                sys.exit(1)
PY
}
run_check "Hygiene check passes (valid testdata, no drive letters, host/LAN IPs, secrets, or vendored upstream)" check_hygiene

echo
echo "=== Summary: $PASS passed, $FAIL failed ==="
test "$FAIL" -eq 0
