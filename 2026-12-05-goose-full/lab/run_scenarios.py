"""Row 36: Goose (aaif-goose/goose v1.61.1) Local Ollama NetOps CLI Builder Lab.

Runs Goose headless (`goose run --with-builtin developer --max-turns 8`) against
local Ollama `qwen3:8b` inside an isolated workspace `/tmp/goose-netops-lab`:
  - Scenario 1: Goose reads `SPEC.md` and builds `cidr_audit.py` (an RFC 5737 CIDR
    overlap & oversized-prefix CLI auditor) plus `test_cidr_audit.py` using its
    built-in `developer` extension.
  - Scenario 2: Independent deterministic verification of Goose's generated tool
    via `pytest` and two real JSON fixtures (overlapping/risky vs. clean subnets).
"""
import json
import os
import pathlib
import shutil
import subprocess
import time

GOOSE_BIN = pathlib.Path.home() / "remake-goose-bin" / "goose"
WORK_DIR = pathlib.Path("/tmp/goose-netops-lab")
OUT_PATH = pathlib.Path("/mnt/c/Users/superuser/ag-lab/remakes/goose/evidence/01-goose-scenarios.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

SPEC_MD = """# NetOps CLI Specification: cidr_audit.py

Build a standalone Python 3 CLI tool named `cidr_audit.py` using ONLY the Python standard library (`ipaddress`, `json`, `sys`, `argparse`):

1. Accepts a positional argument `inventory_json` pointing to a JSON file containing a list of objects:
   `[{"name": "edge-vrf", "cidr": "198.51.100.0/24"}, ...]`
2. Checks every entry for two defects:
   - `oversized`: prefixlen < 16 (e.g. `/8` or `/0`)
   - `overlap`: any pair of entries whose IPv4 networks overlap (`net_a.overlaps(net_b)`)
3. Prints a JSON object to stdout with keys:
   - `total_subnets`: int
   - `oversized`: list of `{"name": ..., "cidr": ...}`
   - `overlaps`: list of `{"a": name_a, "b": name_b, "cidr_a": cidr_a, "cidr_b": cidr_b}`
   - `status`: `"FAIL"` if any oversized or overlap exists, else `"PASS"`
4. Exit code `0` on `"PASS"`, exit code `2` on `"FAIL"`.
5. Also create `test_cidr_audit.py` with at least 3 unit tests covering clean subnets, overlapping subnets, and oversized prefixes, and run it to confirm all tests pass.
"""

RISKY_INVENTORY = [
    {"name": "corp-edge-a", "cidr": "198.51.100.0/24"},
    {"name": "corp-edge-b-overlap", "cidr": "198.51.100.128/25"},
    {"name": "accidental-slash8", "cidr": "10.0.0.0/8"},
]

CLEAN_INVENTORY = [
    {"name": "oob-mgmt-vrf", "cidr": "192.0.2.0/24"},
    {"name": "edge-peering-vrf", "cidr": "198.51.100.0/24"},
    {"name": "dmz-services", "cidr": "203.0.113.0/24"},
]


def run_cmd(cmd: list[str], cwd: pathlib.Path, env: dict | None = None, timeout: int = 240) -> dict:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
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
            "stdout": (exc.stdout or "")[-2000:] if isinstance(exc.stdout, str) else "",
            "stderr": f"TIMEOUT after {timeout}s",
        }


def main() -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    WORK_DIR.mkdir(parents=True)
    (WORK_DIR / "SPEC.md").write_text(SPEC_MD, encoding="utf-8")
    (WORK_DIR / "risky_inventory.json").write_text(json.dumps(RISKY_INVENTORY, indent=2), encoding="utf-8")
    (WORK_DIR / "clean_inventory.json").write_text(json.dumps(CLEAN_INVENTORY, indent=2), encoding="utf-8")

    ver = run_cmd([str(GOOSE_BIN), "--version"], WORK_DIR)
    goose_version = ver["stdout"].strip()

    env = os.environ.copy()
    env["GOOSE_PROVIDER"] = "ollama"
    env["GOOSE_MODEL"] = "qwen3:8b"
    env["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    env["GOOSE_MODE"] = "auto"
    env["GOOSE_DISABLE_KEYRING"] = "1"

    prompt = (
        "Read SPEC.md in the current directory. Implement cidr_audit.py and test_cidr_audit.py "
        "strictly matching every requirement in SPEC.md. Run python3 -m unittest test_cidr_audit.py "
        "to verify all tests pass, then stop."
    )

    s1 = run_cmd(
        [
            str(GOOSE_BIN),
            "run",
            "--no-session",
            "--with-builtin",
            "developer",
            "--max-turns",
            "8",
            "-t",
            prompt,
        ],
        cwd=WORK_DIR,
        env=env,
        timeout=240,
    )

    files_created = sorted(p.name for p in WORK_DIR.iterdir() if p.is_file())
    cidr_audit_exists = (WORK_DIR / "cidr_audit.py").exists()
    test_exists = (WORK_DIR / "test_cidr_audit.py").exists()

    s2_risky = run_cmd(["python3", "cidr_audit.py", "risky_inventory.json"], WORK_DIR) if cidr_audit_exists else {"rc": -2, "stdout": "", "stderr": "cidr_audit.py not created"}
    s2_clean = run_cmd(["python3", "cidr_audit.py", "clean_inventory.json"], WORK_DIR) if cidr_audit_exists else {"rc": -2, "stdout": "", "stderr": "cidr_audit.py not created"}
    s2_tests = run_cmd(["python3", "-m", "unittest", "-v", "test_cidr_audit.py"], WORK_DIR) if test_exists else {"rc": -2, "stdout": "", "stderr": "test_cidr_audit.py not created"}

    evidence = {
        "tool": f"Goose CLI {goose_version} (aaif-goose/goose)",
        "upstream_url": "https://github.com/aaif-goose/goose",
        "upstream_commit": "fa09753f35bfbfc42686c79b2f7e59268ceb9e56",
        "llm_model": "qwen3:8b (local Ollama http://127.0.0.1:11434)",
        "scenario_1_goose_build": {
            "command": "goose run --no-session --with-builtin developer --max-turns 8 -t <spec-prompt>",
            "rc": s1["rc"],
            "elapsed_seconds": s1["elapsed_s"],
            "files_in_workspace": files_created,
            "cidr_audit_created": cidr_audit_exists,
            "test_file_created": test_exists,
            "stdout_tail": s1["stdout"],
            "stderr_tail": s1["stderr"],
        },
        "scenario_2_independent_verification": {
            "risky_inventory_run": s2_risky,
            "clean_inventory_run": s2_clean,
            "unit_tests_run": s2_tests,
        },
        "generated_cidr_audit_preview": (WORK_DIR / "cidr_audit.py").read_text(encoding="utf-8")[:1800] if cidr_audit_exists else "",
    }
    OUT_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"Goose version: {goose_version}")
    print(f"S1 rc={s1['rc']} ({s1['elapsed_s']}s) files={files_created}")
    print(f"S2 risky rc={s2_risky['rc']} | clean rc={s2_clean['rc']} | tests rc={s2_tests['rc']}")


if __name__ == "__main__":
    main()
