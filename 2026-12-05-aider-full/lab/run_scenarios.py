#!/usr/bin/env python3
"""Live Aider 0.86.2 + local Ollama (qwen3:8b) NetOps CLI build & test harness (Row 35)."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

BASE = Path(r"C:\Users\superuser\ag-lab\remakes\aider")
LAB_DIR = BASE / "lab"
REPO_DIR = LAB_DIR / "netaudit_repo"
EVIDENCE_DIR = BASE / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

AIDER_EXE = str(BASE / ".venv" / "Scripts" / "aider.exe")
PYTEST_EXE = str(BASE / ".venv" / "Scripts" / "pytest.exe")
PYTHON_EXE = str(BASE / ".venv" / "Scripts" / "python.exe")

EDGE_CFG = """hostname edge-rtr-01
!
interface GigabitEthernet0/0
 description WAN-UPLINK
 ip address 198.51.100.2 255.255.255.252
!
interface GigabitEthernet0/1
 description LAN-CORP
 ip address 192.0.2.1 255.255.255.0
!
snmp-server community public RO
!
line vty 0 4
 transport input telnet ssh
 login local
!
end
"""

CORE_CFG = """hostname core-sw-01
service password-encryption
!
interface Vlan10
 description MGMT
 ip address 203.0.113.10 255.255.255.0
!
line vty 0 4
 transport input ssh
 login local
!
end
"""

STARTER_CLI = '''#!/usr/bin/env python3
"""NetOps Cisco IOS Configuration Security Auditor CLI."""
import argparse
import json
import sys
from pathlib import Path


def audit_config(text: str, filename: str = "<stdin>") -> list[dict]:
    """Return a list of security finding dicts with keys: rule_id, severity, file, message."""
    # TODO: Implement checks for Telnet on VTY, default SNMP community, and missing password-encryption.
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Cisco IOS configs for security misconfigurations.")
    parser.add_argument("files", nargs="+", help="Config files to audit")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument("--fail-on-high", action="store_true", help="Exit 1 if any HIGH finding exists")
    args = parser.parse_args(argv)
    findings = []
    for f in args.files:
        findings.extend(audit_config(Path(f).read_text(encoding="utf-8"), f))
    if args.as_json:
        print(json.dumps(findings, indent=2))
    else:
        for item in findings:
            print(f"[{item['severity']}] {item['rule_id']} ({item['file']}): {item['message']}")
    if args.fail_on_high and any(x.get("severity") == "HIGH" for x in findings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

STARTER_TESTS = '''import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from audit_cli import audit_config


def test_detects_telnet_on_vty():
    cfg = (ROOT / "sample_configs" / "edge-rtr-01.cfg").read_text(encoding="utf-8")
    findings = audit_config(cfg, "edge-rtr-01.cfg")
    ids = {f["rule_id"] for f in findings}
    assert "NET001" in ids
    telnet_f = [f for f in findings if f["rule_id"] == "NET001"][0]
    assert telnet_f["severity"] == "HIGH"


def test_detects_default_snmp_community():
    cfg = (ROOT / "sample_configs" / "edge-rtr-01.cfg").read_text(encoding="utf-8")
    findings = audit_config(cfg, "edge-rtr-01.cfg")
    ids = {f["rule_id"] for f in findings}
    assert "NET002" in ids
    snmp_f = [f for f in findings if f["rule_id"] == "NET002"][0]
    assert snmp_f["severity"] == "HIGH"


def test_detects_missing_password_encryption():
    cfg = (ROOT / "sample_configs" / "edge-rtr-01.cfg").read_text(encoding="utf-8")
    findings = audit_config(cfg, "edge-rtr-01.cfg")
    ids = {f["rule_id"] for f in findings}
    assert "NET003" in ids
    pw_f = [f for f in findings if f["rule_id"] == "NET003"][0]
    assert pw_f["severity"] == "MEDIUM"


def test_compliant_config_has_zero_findings():
    cfg = (ROOT / "sample_configs" / "core-sw-01.cfg").read_text(encoding="utf-8")
    findings = audit_config(cfg, "core-sw-01.cfg")
    assert findings == []


def test_cli_json_and_fail_on_high():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "audit_cli.py"), str(ROOT / "sample_configs" / "edge-rtr-01.cfg"), "--json", "--fail-on-high"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert len(data) == 3
'''


def run(cmd, cwd, env=None, timeout=240):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
    return {
        "cmd": cmd if isinstance(cmd, str) else " ".join(cmd),
        "returncode": p.returncode,
        "elapsed_seconds": round(time.time() - t0, 2),
        "stdout": p.stdout[-6000:],
        "stderr": p.stderr[-3000:],
    }


def setup_repo():
    if REPO_DIR.exists():
        # Rename instead of deleting to obey never-delete rule
        backup = LAB_DIR / f"netaudit_repo_prev_{int(time.time())}"
        shutil.move(str(REPO_DIR), str(backup))
    (REPO_DIR / "sample_configs").mkdir(parents=True, exist_ok=True)
    (REPO_DIR / "tests").mkdir(parents=True, exist_ok=True)
    (REPO_DIR / "sample_configs" / "edge-rtr-01.cfg").write_text(EDGE_CFG, encoding="utf-8")
    (REPO_DIR / "sample_configs" / "core-sw-01.cfg").write_text(CORE_CFG, encoding="utf-8")
    (REPO_DIR / "audit_cli.py").write_text(STARTER_CLI, encoding="utf-8")
    (REPO_DIR / "tests" / "test_audit_cli.py").write_text(STARTER_TESTS, encoding="utf-8")

    run(["git", "init", "-b", "main"], REPO_DIR)
    run(["git", "config", "user.name", "Lab Engineer"], REPO_DIR)
    run(["git", "config", "user.email", "lab@example.invalid"], REPO_DIR)
    run(["git", "add", "."], REPO_DIR)
    run(["git", "commit", "-m", "Initial starter CLI skeleton and failing pytest spec"], REPO_DIR)


def main():
    t0 = time.time()
    setup_repo()
    env = os.environ.copy()
    env["OLLAMA_API_BASE"] = "http://127.0.0.1:11434"
    env["AIDER_ANALYTICS"] = "false"
    env["PYTHONIOENCODING"] = "utf-8"

    ver = run([AIDER_EXE, "--version"], REPO_DIR, env=env)
    baseline_pytest = run([PYTEST_EXE, "-q"], REPO_DIR, env=env)
    print("Baseline pytest rc:", baseline_pytest["returncode"])

    # ---------------- SCENARIO 1: BUILD AUDITOR FROM SPEC + AUTO-TEST + AUTO-COMMIT ----------------
    msg1 = (
        "Implement audit_config(text, filename) in audit_cli.py so all 5 tests in tests/test_audit_cli.py pass: "
        "1) NET001 (severity HIGH) if any line contains 'transport input' and 'telnet' (case-insensitive). "
        "2) NET002 (severity HIGH) if any line contains 'snmp-server community public' or 'snmp-server community private' (case-insensitive). "
        "3) NET003 (severity MEDIUM) if 'service password-encryption' is missing from the config. "
        "Return dicts with keys rule_id, severity, file, message. Do not modify tests/test_audit_cli.py."
    )
    s1_aider = run(
        [
            AIDER_EXE,
            "--model", "ollama_chat/llama3.1:8b",
            "--no-show-model-warnings",
            "--no-check-update",
            "--no-auto-lint",
            "--no-stream",
            "--yes-always",
            "--auto-test",
            "--test-cmd", f"{PYTHON_EXE} -m pytest -q",
            "--read", "sample_configs/edge-rtr-01.cfg",
            "--read", "tests/test_audit_cli.py",
            "--message", msg1,
            "audit_cli.py",
        ],
        REPO_DIR,
        env=env,
        timeout=240,
    )
    s1_pytest = run([PYTEST_EXE, "-v"], REPO_DIR, env=env)
    s1_cli_json = run([PYTHON_EXE, "audit_cli.py", "sample_configs/edge-rtr-01.cfg", "--json", "--fail-on-high"], REPO_DIR, env=env)
    s1_cli_clean = run([PYTHON_EXE, "audit_cli.py", "sample_configs/core-sw-01.cfg", "--json", "--fail-on-high"], REPO_DIR, env=env)
    print("Scenario 1 pytest rc:", s1_pytest["returncode"])

    # ---------------- SCENARIO 2: ADD SUMMARY COUNT + --no-auto-commits GUARDRAIL ----------------
    msg2 = (
        "Add a --summary flag to main() in audit_cli.py that prints a single line: "
        "'SUMMARY: total=<N> high=<H> medium=<M>' after auditing the files, while keeping --json and default output unchanged. "
        "Keep all existing tests passing."
    )
    s2_aider = run(
        [
            AIDER_EXE,
            "--model", "ollama_chat/llama3.1:8b",
            "--no-show-model-warnings",
            "--no-check-update",
            "--no-auto-lint",
            "--no-stream",
            "--no-auto-commits",
            "--yes-always",
            "--message", msg2,
            "audit_cli.py",
        ],
        REPO_DIR,
        env=env,
        timeout=240,
    )
    s2_git_status = run(["git", "status", "--short"], REPO_DIR, env=env)
    s2_git_diff = run(["git", "diff", "audit_cli.py"], REPO_DIR, env=env)
    s2_summary_run = run([PYTHON_EXE, "audit_cli.py", "sample_configs/edge-rtr-01.cfg", "--summary"], REPO_DIR, env=env)
    s2_pytest = run([PYTEST_EXE, "-v"], REPO_DIR, env=env)
    git_log = run(["git", "log", "--oneline", "--stat", "-n", "5"], REPO_DIR, env=env)
    edge_unchanged = (REPO_DIR / "sample_configs" / "edge-rtr-01.cfg").read_text(encoding="utf-8") == EDGE_CFG

    report = {
        "upstream_repo": "https://github.com/Aider-AI/aider",
        "upstream_commit": "5dc9490",
        "aider_version": ver["stdout"].strip(),
        "model": "ollama_chat/llama3.1:8b (127.0.0.1:11434)",
        "baseline_pytest": baseline_pytest,
        "scenario1_build_and_autotest": {
            "aider_run": s1_aider,
            "pytest_after": s1_pytest,
            "cli_vulnerable_json": s1_cli_json,
            "cli_compliant_json": s1_cli_clean,
        },
        "scenario2_no_auto_commits_guardrail": {
            "aider_run": s2_aider,
            "git_status_uncommitted": s2_git_status,
            "git_diff": s2_git_diff,
            "cli_summary_run": s2_summary_run,
            "pytest_after": s2_pytest,
        },
        "git_log": git_log,
        "read_only_config_unchanged": edge_unchanged,
        "final_audit_cli_py": (REPO_DIR / "audit_cli.py").read_text(encoding="utf-8"),
        "total_elapsed_seconds": round(time.time() - t0, 2),
    }

    out = EVIDENCE_DIR / "01-aider-scenarios.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out}")
    print("S1 pytest rc:", s1_pytest["returncode"], "| S2 pytest rc:", s2_pytest["returncode"])
    print("Uncommitted status:", s2_git_status["stdout"].strip())
    print("Read-only config untouched:", edge_unchanged)


if __name__ == "__main__":
    main()
