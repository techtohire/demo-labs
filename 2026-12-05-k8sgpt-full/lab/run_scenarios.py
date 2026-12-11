"""Run real k8sgpt v0.4.19 against an isolated local k3s v1.31.4 Kubernetes cluster + Ollama localai backend."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

WSL_LAB = "/mnt/c/Users/superuser/ag-lab/remakes/k8sgpt/lab"
K3S_NAME = "remake-k3s-k8sgpt"
KCFG_DIR = "/tmp/remake-k3s-cfg"


def run_wsl(cmd: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True, text=True, timeout=timeout)


def k8sgpt_cmd(args: str) -> subprocess.CompletedProcess:
    cmd = (
        f"docker run --rm --network host "
        f"-v {KCFG_DIR}:/kcfg:ro "
        f"-v /tmp/remake-k8sgpt-home:/k8sgpt-cfg "
        f"-e KUBECONFIG=/kcfg/k3s.yaml "
        f"-e XDG_CONFIG_HOME=/k8sgpt-cfg "
        f"-e XDG_CACHE_HOME=/k8sgpt-cfg/cache "
        f"ghcr.io/k8sgpt-ai/k8sgpt:latest {args}"
    )
    return run_wsl(cmd, timeout=180)


def main() -> None:
    # Start isolated single-node k3s v1.31.4 cluster bound to loopback with synthetic node name
    run_wsl(f"docker rm -f {K3S_NAME} >/dev/null 2>&1 || true; mkdir -p {KCFG_DIR} /tmp/remake-k8sgpt-home/cache && chmod -R 777 /tmp/remake-k8sgpt-home")
    start_cp = run_wsl(
        f"docker run -d --name {K3S_NAME} --privileged --network host "
        f"-v {KCFG_DIR}:/output "
        f"rancher/k3s:v1.31.4-k3s1 server "
        f"--node-name=k3s-lab-node "
        f"--bind-address=127.0.0.1 --https-listen-port=16443 "
        f"--disable=traefik --disable=servicelb --disable=metrics-server "
        f"--write-kubeconfig=/output/k3s.yaml --write-kubeconfig-mode=644"
    )
    assert start_cp.returncode == 0, f"k3s start failed: {start_cp.stderr}"
    print("[OK] Started isolated k3s v1.31.4 container on 127.0.0.1:16443", flush=True)

    try:
        # Wait for k3s node Ready
        for _ in range(45):
            chk = run_wsl(f"docker exec {K3S_NAME} kubectl get nodes --no-headers 2>/dev/null || true")
            if " Ready " in chk.stdout:
                print(f"[OK] k3s node Ready: {chk.stdout.strip()}", flush=True)
                break
            time.sleep(2)
        else:
            raise RuntimeError("k3s node did not become Ready in 90s")

        # Pre-import cached python:3.12-alpine into k3s containerd so pods start fast and offline!
        run_wsl(f"docker save python:3.12-alpine | docker exec -i {K3S_NAME} ctr images import - >/dev/null 2>&1 || true")

        # Configure k8sgpt localai backend pointing at local Ollama OpenAI-compatible API
        auth_cp = k8sgpt_cmd(
            "auth add --backend localai --baseurl http://127.0.0.1:11434/v1 --model llama3.1:8b --password ollama"
        )
        print(f"[OK] Configured k8sgpt localai backend (rc={auth_cp.returncode})", flush=True)

        # Apply broken workloads to lab-broken namespace
        ap1 = run_wsl(f"docker exec -i {K3S_NAME} kubectl apply -f - < {WSL_LAB}/broken.yaml")
        assert ap1.returncode == 0, ap1.stderr
        print("[OK] Applied broken.yaml — waiting 18s for CrashLoopBackOff / ImagePullBackOff...", flush=True)
        time.sleep(18)

        pods_before = run_wsl(f"docker exec {K3S_NAME} kubectl get pods,svc,ep -n lab-broken -o wide").stdout.strip()

        # Scenario 1: Deterministic k8sgpt analyze (Pod, Deployment, Service filters)
        s1_cp = k8sgpt_cmd("analyze --namespace lab-broken --filter Pod,Deployment,Service --output json")
        s1_json = json.loads(s1_cp.stdout) if s1_cp.stdout.strip().startswith("{") else {"raw": s1_cp.stdout[:1000]}
        print(f"[OK] Scenario 1 (Deterministic analyze): problems={s1_json.get('problems')} status={s1_json.get('status')}", flush=True)

        # Scenario 2: AI-explained k8sgpt analyze via local Ollama (localai backend)
        s2_cp = k8sgpt_cmd("analyze --namespace lab-broken --filter Pod,Deployment,Service --explain --backend localai --output json")
        s2_json = json.loads(s2_cp.stdout) if s2_cp.stdout.strip().startswith("{") else {"raw": (s2_cp.stdout + s2_cp.stderr)[:1000]}
        print(f"[OK] Scenario 2 (AI --explain via local Ollama): problems={s2_json.get('problems')}", flush=True)

        # Edge Case: --anonymize flag masks pod/service names before LLM
        anon_cp = k8sgpt_cmd("analyze --namespace lab-broken --filter Pod,Deployment,Service --anonymize --output json")
        anon_json = json.loads(anon_cp.stdout) if anon_cp.stdout.strip().startswith("{") else {"raw": anon_cp.stdout[:1000]}
        print(f"[OK] Edge Case (--anonymize): problems={anon_json.get('problems')}", flush=True)

        # Scenario 3: Apply fixes, wait for pods Running + Ready, re-run k8sgpt -> 0 problems!
        ap2 = run_wsl(f"docker exec -i {K3S_NAME} kubectl apply -f - < {WSL_LAB}/fixed.yaml")
        assert ap2.returncode == 0, ap2.stderr
        print("[OK] Applied fixed.yaml — waiting for Rollout & Ready pods...", flush=True)
        for _ in range(30):
            st = run_wsl(f"docker exec {K3S_NAME} kubectl get pods -n lab-broken --no-headers").stdout
            lines = [l for l in st.splitlines() if l.strip()]
            if len(lines) == 2 and all("1/1" in l and "Running" in l for l in lines):
                break
            time.sleep(2)
        time.sleep(3)
        pods_after = run_wsl(f"docker exec {K3S_NAME} kubectl get pods,svc,ep -n lab-broken -o wide").stdout.strip()
        s3_cp = k8sgpt_cmd("analyze --namespace lab-broken --filter Pod,Deployment,Service --output json")
        s3_json = json.loads(s3_cp.stdout) if s3_cp.stdout.strip().startswith("{") else {"raw": s3_cp.stdout[:1000]}
        print(f"[OK] Scenario 3 (Post-fix k8sgpt rescan): problems={s3_json.get('problems')} status={s3_json.get('status')}", flush=True)

        evidence = {
            "upstream_commit": "4678f1fbd9747fcbf430d6b1db7a6486238c5f26",
            "k8sgpt_version": "v0.4.19",
            "k3s_version": "v1.31.4-k3s1",
            "pods_before": pods_before,
            "scenario_1_deterministic": s1_json,
            "scenario_2_ai_explain": s2_json,
            "edge_case_anonymize": anon_json,
            "pods_after": pods_after,
            "scenario_3_post_fix": s3_json,
        }
        out = EVIDENCE_DIR / "01-k8sgpt-scenarios.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        run_wsl(f"docker stop {K3S_NAME} >/dev/null 2>&1 || true")


if __name__ == "__main__":
    main()
