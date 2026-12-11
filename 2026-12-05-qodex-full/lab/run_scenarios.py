"""Row 37: QodeX CLI (v2.40.0) Local-First Coding Agent Config Auditor Lab.

Runs QodeX 2.40.0 natively on Windows Node.js against local Ollama (`qwen3:8b`)
inside an isolated workspace `C:/Users/superuser/ag-lab/remakes/qodex/.workspace`:
  - Pre-seeds a deterministic unittest suite (`tests/test_auditor.py`) testing a
    Cisco IOS config auditor (`src/auditor.py`) for Telnet, SNMPv2c `public`,
    and `permit ip any any`.
  - Scenario 1: Runs `qodex -p <prompt> -y -m qwen3:8b --scope src/ --verify "python -m unittest tests/test_auditor.py" --receipt receipt.json`
    with `QODEX_AUDIT_KEY` set for signed tamper-evident receipts.
  - Scenario 2: Verifies the signed receipt via `qodex receipt verify receipt.json`
    and independently runs `tests/test_auditor.py`.
"""
import json
import os
import pathlib
import shutil
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
QODEX_BIN = pathlib.Path(os.environ.get("QODEX_BIN", str(ROOT / ".runtime" / "bin" / "qodex.mjs")))
WORK_DIR = pathlib.Path(os.environ.get("QODEX_WORK_DIR", str(ROOT / ".workspace")))
OUT_PATH = ROOT / "evidence" / "01-qodex-scenarios.json"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
PY_BIN = os.environ.get("PY_BIN", "python3" if os.name != "nt" else "python")

TEST_AUDITOR_PY = """import unittest
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
from auditor import audit_ios_config

VULN = '''hostname edge-rtr-01
snmp-server community public RO
ip access-list extended EDGE-IN
 permit ip any any
line vty 0 4
 transport input telnet ssh
'''

CLEAN = '''hostname edge-rtr-01
snmp-server group NETOPS v3 priv
ip access-list extended EDGE-IN
 permit tcp 198.51.100.2 0.0.0.0 any eq 179
 deny ip any any log
line vty 0 4
 transport input ssh
'''

class TestAuditor(unittest.TestCase):
    def test_detects_all_three_defects(self):
        findings = audit_ios_config(VULN)
        codes = {f["code"] for f in findings}
        self.assertEqual(codes, {"SNMP_PUBLIC", "WILDCARD_ACL", "TELNET_ENABLED"})

    def test_clean_config_returns_zero_findings(self):
        self.assertEqual(audit_ios_config(CLEAN), [])

if __name__ == "__main__":
    unittest.main()
"""

STUB_AUDITOR_PY = """\"\"\"Cisco IOS security config auditor — implement audit_ios_config(text).\"\"\"

def audit_ios_config(config_text: str) -> list[dict]:
    # TODO: return list of {"code": ..., "line": ...} for:
    # - SNMP_PUBLIC: line contains 'snmp-server community public'
    # - WILDCARD_ACL: line contains 'permit ip any any'
    # - TELNET_ENABLED: line contains 'transport input' and 'telnet'
    return []
"""


def run_cmd(cmd: list[str], cwd: pathlib.Path, env: dict | None = None, timeout: int = 240) -> dict:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
        return {
            "rc": proc.returncode,
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "stdout": proc.stdout[-2500:],
            "stderr": proc.stderr[-1500:],
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "rc": -1,
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "stdout": (exc.stdout or "")[-1500:] if isinstance(exc.stdout, str) else "",
            "stderr": f"TIMEOUT after {timeout}s",
        }


def main() -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    (WORK_DIR / "src").mkdir(parents=True)
    (WORK_DIR / "tests").mkdir(parents=True)
    (WORK_DIR / "src" / "auditor.py").write_text(STUB_AUDITOR_PY, encoding="utf-8")
    (WORK_DIR / "tests" / "test_auditor.py").write_text(TEST_AUDITOR_PY, encoding="utf-8")

    ver = run_cmd(["node", str(QODEX_BIN), "--version"], WORK_DIR)
    baseline = run_cmd([PY_BIN, "-m", "unittest", "-v", "tests/test_auditor.py"], WORK_DIR)

    env = os.environ.copy()
    env["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    env["OLLAMA_BASE_URL"] = "http://127.0.0.1:11434"
    env["QODEX_AUDIT_KEY"] = "lab-synthetic-hmac-key-2026"

    receipt_file = WORK_DIR / "receipt.json"
    prompt = (
        "Edit ONLY src/auditor.py so audit_ios_config(config_text) returns a list of dicts "
        "with keys 'code' and 'line' detecting SNMP_PUBLIC ('snmp-server community public'), "
        "WILDCARD_ACL ('permit ip any any'), and TELNET_ENABLED ('transport input' with 'telnet') "
        f"so {PY_BIN} -m unittest tests/test_auditor.py passes."
    )

    s1 = run_cmd(
        [
            "node",
            str(QODEX_BIN),
            "-p",
            prompt,
            "-y",
            "-m",
            "llama3.1:8b",
            "--scope",
            "src/",
            "--verify",
            f"{PY_BIN} -m unittest tests/test_auditor.py",
            "--receipt",
            str(receipt_file),
            "--max-wall",
            "180",
        ],
        cwd=WORK_DIR,
        env=env,
        timeout=210,
    )

    post_tests = run_cmd([PY_BIN, "-m", "unittest", "-v", "tests/test_auditor.py"], WORK_DIR)
    receipt_verify = (
        run_cmd(["node", str(QODEX_BIN), "receipt", "verify", str(receipt_file)], WORK_DIR, env=env)
        if receipt_file.exists()
        else {"rc": -2, "stdout": "", "stderr": "receipt.json not created"}
    )
    receipt_data = json.loads(receipt_file.read_text(encoding="utf-8")) if receipt_file.exists() else {}

    evidence = {
        "tool": f"QodeX CLI {ver['stdout'].strip()} (QodeXcli/QodeX)",
        "upstream_url": "https://github.com/QodeXcli/QodeX",
        "upstream_commit": "498d4cd444449594c3fc80a6cd9d3b1c1e66094f",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434)",
        "baseline_unittest": baseline,
        "scenario_1_qodex_scoped_verified_build": {
            "rc": s1["rc"],
            "elapsed_seconds": s1["elapsed_s"],
            "flags": ["--scope src/", "--verify 'python -m unittest tests/test_auditor.py'", "--receipt receipt.json"],
            "stdout_tail": s1["stdout"],
            "stderr_tail": s1["stderr"],
        },
        "scenario_2_post_verification_and_receipt": {
            "post_unittest": post_tests,
            "receipt_created": receipt_file.exists(),
            "receipt_verify": receipt_verify,
            "receipt_summary": {k: receipt_data.get(k) for k in ("schemaVersion", "status", "model", "scope", "verifyExitCode", "rolledBack", "signature") if k in receipt_data} if isinstance(receipt_data, dict) else {},
        },
        "final_auditor_py": (WORK_DIR / "src" / "auditor.py").read_text(encoding="utf-8"),
    }
    OUT_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"QodeX {ver['stdout'].strip()} | baseline rc={baseline['rc']} | S1 rc={s1['rc']} ({s1['elapsed_s']}s)")
    print(f"post_tests rc={post_tests['rc']} | receipt_created={receipt_file.exists()} | receipt_verify rc={receipt_verify['rc']}")


if __name__ == "__main__":
    main()
