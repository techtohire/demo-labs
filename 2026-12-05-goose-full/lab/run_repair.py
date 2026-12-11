"""Row 36 Scenario 3: Feed Goose's own TypeError traceback back into Goose 1.61.1 to prove self-repair."""
import json
import os
import pathlib
import subprocess
import time

GOOSE_BIN = pathlib.Path.home() / "remake-goose-bin" / "goose"
WORK_DIR = pathlib.Path("/tmp/goose-netops-lab")
EVIDENCE_PATH = pathlib.Path("/mnt/c/Users/superuser/ag-lab/remakes/goose/evidence/01-goose-scenarios.json")


def run_cmd(cmd: list[str], cwd: pathlib.Path, env: dict | None = None, timeout: int = 180) -> dict:
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
    return {
        "rc": proc.returncode,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "stdout": proc.stdout[-2500:],
        "stderr": proc.stderr[-1500:],
    }


def main() -> None:
    evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    env = os.environ.copy()
    env["GOOSE_PROVIDER"] = "ollama"
    env["GOOSE_MODEL"] = "qwen3:8b"
    env["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    env["GOOSE_MODE"] = "auto"
    env["GOOSE_DISABLE_KEYRING"] = "1"

    fix_prompt = (
        "Running `python3 cidr_audit.py risky_inventory.json` failed with:\n"
        "TypeError: Object of type IPv4Network is not JSON serializable\n"
        "Fix `oversized` in cidr_audit.py so each item is only `{\"name\": entry[\"name\"], \"cidr\": entry[\"cidr\"]}` "
        "(without the IPv4Network object), then run `python3 cidr_audit.py risky_inventory.json` and "
        "`python3 cidr_audit.py clean_inventory.json` to confirm risky exits 2 with status FAIL and clean exits 0 with status PASS."
    )

    repair = run_cmd(
        [
            str(GOOSE_BIN),
            "run",
            "--no-session",
            "--with-builtin",
            "developer",
            "--max-turns",
            "6",
            "-t",
            fix_prompt,
        ],
        cwd=WORK_DIR,
        env=env,
        timeout=180,
    )

    post_risky = run_cmd(["python3", "cidr_audit.py", "risky_inventory.json"], WORK_DIR)
    post_clean = run_cmd(["python3", "cidr_audit.py", "clean_inventory.json"], WORK_DIR)

    evidence["scenario_3_self_repair"] = {
        "goose_repair_run": {
            "rc": repair["rc"],
            "elapsed_seconds": repair["elapsed_s"],
            "stdout_tail": repair["stdout"],
        },
        "post_repair_risky_run": post_risky,
        "post_repair_clean_run": post_clean,
        "repair_verified": post_risky["rc"] == 2 and '"FAIL"' in post_risky["stdout"] and post_clean["rc"] == 0 and '"PASS"' in post_clean["stdout"],
    }
    evidence["repaired_cidr_audit_code"] = (WORK_DIR / "cidr_audit.py").read_text(encoding="utf-8")[:2000]
    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"Repair rc={repair['rc']} ({repair['elapsed_s']}s)")
    print(f"Post risky: rc={post_risky['rc']} | {post_risky['stdout'].strip()}")
    print(f"Post clean: rc={post_clean['rc']} | {post_clean['stdout'].strip()}")
    print(f"repair_verified={evidence['scenario_3_self_repair']['repair_verified']}")


if __name__ == "__main__":
    main()
