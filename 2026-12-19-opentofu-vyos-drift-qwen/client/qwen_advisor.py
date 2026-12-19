#!/usr/bin/env python3
"""Local Qwen4-35B-A3B OpenTofu Drift Impact Advisor (strictly grounded JSON, temp=0, thinking=off)."""
import argparse, json, os, pathlib, sqlite3, time
import requests

LAB_DIR = pathlib.Path.home() / "opentofu-vyos-drift-qwen"
ENV_PATH = LAB_DIR / ".env"
DB_PATH = LAB_DIR / "data" / "drift_ci.db"

def load_env():
    cfg = {}
    if ENV_PATH.is_file():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    base_url = os.environ.get("LLM_BASE_URL", cfg.get("LLM_BASE_URL", "")).rstrip("/")
    api_key = os.environ.get("LLM_API_KEY", cfg.get("LLM_API_KEY", ""))
    model = os.environ.get("LLM_MODEL", cfg.get("LLM_MODEL", "qwen4-35b-a3b"))
    if not base_url or not api_key:
        raise RuntimeError("Missing LLM_BASE_URL or LLM_API_KEY in .env")
    return base_url, api_key, model

SYSTEM_PROMPT = """You are a senior network infrastructure CI/CD advisor analyzing an OpenTofu drift plan against a live VyOS router.
Rules:
1. Respond with ONLY valid JSON matching the exact schema requested. No markdown fences.
2. Ground EVERY claim strictly in the provided OpenTofu plan diff and live VyOS BGP/routing telemetry. Never invent prefixes, AS numbers, resource names, or rule numbers not present in the input.
3. For each drifted resource, explain the real operational impact of the out-of-band CLI change and whether running tofu apply is safe and recommended.
4. Set recommended_action to:
   - "NO_ACTION" when exit_code == 0 and drifted_count == 0
   - "REMEDIATE_WITH_TOFU_APPLY" when unauthorized out-of-band drift degrades security/filtering or drops expected BGP prefixes and OpenTofu desired state restores the baseline.
5. Output JSON schema:
{
  "risk_level": "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
  "summary": "2-3 sentence grounded executive summary",
  "drifted_resources": [
    {
      "address": "exact OpenTofu resource address",
      "vyos_path": "exact VyOS path",
      "change_summary": "concise live -> desired summary",
      "impact": "operational / security / routing impact"
    }
  ],
  "bgp_impact": "exact observed effect on eBGP neighbor 10.10.12.2 (AS 65002) and received prefixes",
  "blast_radius": "scope of affected routing/control-plane components",
  "recommended_action": "NO_ACTION" | "REMEDIATE_WITH_TOFU_APPLY" | "HOLD_FOR_REVIEW",
  "remediation_command": "tofu apply -auto-approve -parallelism=1 data/tfplan.bin",
  "citations": ["list of exact resource addresses, prefixes, and AS numbers cited from input"]
}"""

def analyze_payload(payload: dict) -> dict:
    base_url, api_key, model = load_env()
    t0 = time.time()
    body = {
        "model": model,
        "temperature": 0,
        "max_tokens": 2048,
        "chat_template_kwargs": {"enable_thinking": False},
        
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, indent=2)},
        ],
    }
    r = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=body,
        timeout=180,
    )
    r.raise_for_status()
    data = r.json()
    content = data["choices"][0]["message"]["content"].strip()
    fence = chr(96) * 3
    if content.startswith(fence):
        content = content.split("\n", 1)[1].rsplit(fence, 1)[0].strip()
    parsed = json.loads(content)
    parsed["_meta"] = {
        "model": model,
        "latency_s": round(time.time() - t0, 2),
        "prompt_tokens": data.get("usage", {}).get("prompt_tokens"),
        "completion_tokens": data.get("usage", {}).get("completion_tokens"),
    }
    return parsed

def analyze_latest_run(run_id=None):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM ci_runs WHERE id=?", (run_id,)).fetchone() if run_id else con.execute("SELECT * FROM ci_runs ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        con.close()
        raise RuntimeError("No CI runs found in drift_ci.db")
    payload = {
        "run_id": row["id"],
        "exit_code": row["exit_code"],
        "status": row["status"],
        "drifted_count": row["drifted_count"],
        "live_router": {
            "hostname": "vyos-edge",
            "local_as": 65001,
            "ebgp_peer": "10.10.12.2",
            "peer_as": 65002,
            "bgp_prefixes_rcvd": row["bgp_prefixes_rcvd"],
            "bgp_routes_in_rib": json.loads(row["bgp_routes_json"]),
            "expected_baseline_routes": ["10.255.0.2/32", "198.51.100.0/24"],
        },
        "drifted_resources": json.loads(row["diffs_json"]),
    }
    analysis = analyze_payload(payload)
    con.execute("UPDATE ci_runs SET qwen_json=? WHERE id=?", (json.dumps(analysis), row["id"]))
    con.commit()
    con.close()
    return analysis

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", type=int, default=None)
    args = ap.parse_args()
    print(json.dumps(analyze_latest_run(args.run_id), indent=2))

if __name__ == "__main__":
    main()
