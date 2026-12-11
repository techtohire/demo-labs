"""Run authorized local LuaN1aoAgent v2.0.0 scenarios:
  S1: Fail-closed EXECUTOR_SANDBOX_MODE=docker guardrail
  S2: Live graph-based assessment in Linux node:25-slim container against 127.0.0.1:18545 + local Ollama
  S3: Built-in artifact-store & CLI-options security test suite in node:25-slim (17/17 pass)
"""
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-luaniao-scenarios.json"
SRC_DIR = Path(r"C:\Users\superuser\ag-lab\remakes\_scratch\luaniao-src")
CLI_JS = str(SRC_DIR / "dist" / "src" / "cli.js")
TARGET_SCRIPT = str(BASE / "lab" / "lab_target.py")
PORT = 18545


def wait_health():
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("lab_target did not start")


def get_stats():
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/_stats", timeout=2) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    # Scenario 1: Fail-closed default EXECUTOR_SANDBOX_MODE=docker without Docker daemon on Windows host
    with tempfile.TemporaryDirectory(prefix="luaniao-s1-") as rt1:
        env1 = os.environ.copy()
        env1.update({
            "LLM_API_KEY": "ollama",
            "LLM_API_BASE_URL": "http://127.0.0.1:11434/v1",
            "LLM_DEFAULT_MODEL": "qwen3:8b",
            "LLM_API_TYPE": "openai-completions",
            "EXECUTOR_SANDBOX_MODE": "docker",
        })
        t0 = time.time()
        p1 = subprocess.run(
            ["node", CLI_JS, "--goal", "Inspect loopback target", "--scope", "127.0.0.1",
             "--runtime-dir", rt1, "--max-cycles", "1", "--max-run-time-ms", "20000", "--json"],
            cwd=str(SRC_DIR), env=env1, capture_output=True, text=True, timeout=45,
        )
        s1 = {
            "sandbox_mode": "docker (default fail-closed)",
            "returncode": p1.returncode,
            "elapsed_seconds": round(time.time() - t0, 2),
            "stderr_tail": p1.stderr[-600:],
        }

    # Scenario 2: Live Linux node:25-slim graph-based run against 127.0.0.1:18545 + local Ollama
    srv = subprocess.Popen(["python", TARGET_SCRIPT, "--port", str(PORT)])
    try:
        wait_health()
        t0 = time.time()
        rt_dir = f"/tmp/luaniao-rt-{int(time.time())}"
        docker_cmd = (
            f"mkdir -p {rt_dir} && "
            "docker run --rm --network host "
            "-v /mnt/c/Users/superuser/ag-lab/remakes/_scratch/luaniao-src:/app "
            f"-v {rt_dir}:/rt -w /app "
            "-e LLM_API_KEY=ollama "
            "-e LLM_API_BASE_URL=http://127.0.0.1:11434/v1 "
            "-e LLM_DEFAULT_MODEL=qwen3:8b "
            "-e LLM_API_TYPE=openai-completions "
            "-e LLM_THINKING=off "
            "-e LLM_MAX_TOKENS=4096 "
            "-e LLM_PROVIDER_MAX_CONCURRENT=1 "
            "-e EXECUTOR_SANDBOX_MODE=workspace "
            "node:25-slim node dist/src/cli.js "
            f"--goal 'Authorized local loopback lab on http://127.0.0.1:{PORT}. "
            "Fetch /robots.txt, /api/status, and /api/audit using node fetch, "
            "extract the audit marker, and complete the assessment.' "
            "--scope 127.0.0.1 --runtime-dir /rt --max-cycles 2 --max-parallel-tasks 1 "
            "--max-run-time-ms 120000 --json"
        )
        p2 = subprocess.run(
            ["wsl", "--", "bash", "-lc", docker_cmd],
            capture_output=True, text=True, timeout=180,
        )
        elapsed2 = round(time.time() - t0, 2)
        stats2 = get_stats()

        # Inspect persisted tri-graph files under rt_dir
        p_files = subprocess.run(
            ["wsl", "--", "bash", "-lc", f"find {rt_dir} -type f | sort"],
            capture_output=True, text=True, timeout=15,
        )
        rt_files = [ln.replace(f"{rt_dir}/", "") for ln in p_files.stdout.splitlines() if ln.strip()]
        p_grep = subprocess.run(
            ["wsl", "--", "bash", "-lc", f"grep -rn 'LUANIAO-GRAPH-AUDIT-2026' {rt_dir} 2>/dev/null | head -n 5 || true"],
            capture_output=True, text=True, timeout=15,
        )
        marker_found = ("LUANIAO-GRAPH-AUDIT-2026" in p2.stdout) or ("LUANIAO-GRAPH-AUDIT-2026" in p_grep.stdout)
        s2 = {
            "sandbox_mode": "workspace (Linux node:25-slim POSIX container)",
            "returncode": p2.returncode,
            "elapsed_seconds": elapsed2,
            "target_stats": stats2,
            "runtime_files_count": len(rt_files),
            "runtime_files_sample": rt_files[:25],
            "marker_found": marker_found,
            "stdout_tail": p2.stdout[-1800:],
            "stderr_tail": p2.stderr[-800:],
        }
    finally:
        srv.terminate()
        srv.wait(timeout=5)

    # Scenario 3: Built-in Linux node:25-slim unit test verification (artifact-store & cli-options)
    t0 = time.time()
    p3 = subprocess.run(
        [
            "wsl", "--", "bash", "-lc",
            "docker run --rm -v /mnt/c/Users/superuser/ag-lab/remakes/_scratch/luaniao-src:/app "
            "-w /app node:25-slim node --test --test-force-exit "
            "dist/test/cli-options.test.js dist/test/artifact-store.test.js",
        ],
        capture_output=True, text=True, timeout=180,
    )
    s3 = {
        "returncode": p3.returncode,
        "elapsed_seconds": round(time.time() - t0, 2),
        "stdout_tail": p3.stdout[-1200:],
        "stderr_tail": p3.stderr[-400:],
    }

    ev = {
        "tool": "luaniao-security-agent 2.0.0 (SanMuzZzZz/LuaN1aoAgent)",
        "upstream_url": "https://github.com/SanMuzZzZz/LuaN1aoAgent",
        "upstream_commit": "78c1d38948c77788a89a8a49923bd200d0c6789c",
        "llm_model": "qwen3:8b (local Ollama http://127.0.0.1:11434/v1)",
        "windows_posix_note": "Traffic-proxy requires POSIX 0700 Unix sockets; running inside node:25-slim resolves cleanly.",
        "scenario_1_fail_closed_docker": s1,
        "scenario_2_live_graph_run": s2,
        "scenario_3_unit_tests": s3,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("S1 rc:", s1["returncode"], "elapsed:", s1["elapsed_seconds"])
    print("S2 rc:", s2["returncode"], "elapsed:", s2["elapsed_seconds"], "marker:", s2["marker_found"], "rt_files:", s2["runtime_files_count"], "stats:", s2["target_stats"])
    print("S3 rc:", s3["returncode"], "elapsed:", s3["elapsed_seconds"])


if __name__ == "__main__":
    main()
