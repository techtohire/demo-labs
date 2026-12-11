"""Generate 3 synthetic RFC 2606 .eml fixtures (phishing, BEC, benign) and run
Hookline v0.1.0 offline (--no-intel) in both deterministic (--no-ai) and hybrid
local Ollama (llama3.1:8b) modes."""
import json
import os
import subprocess
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-hookline-scenarios.json"
CFG = str(BASE / "lab" / "hookline.toml")
HL_BIN = os.path.expanduser("~/remake-hookline-venv/bin/hookline")

EMLS = {
    "01_cred_phish.eml": (
        "From: NetOps IT Security <security@net0ps-corp.example>\r\n"
        "To: engineer@netops-corp.example\r\n"
        "Subject: URGENT: VPN Token Expires in 2 Hours - Re-Verify Now\r\n"
        "Date: Sat, 05 Dec 2026 10:15:00 +0000\r\n"
        "Message-ID: <phish-001@net0ps-corp.example>\r\n"
        "Authentication-Results: mx1.netops-corp.example; spf=fail smtp.mailfrom=net0ps-corp.example; dkim=fail; dmarc=fail\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Your corporate VPN MFA token will be suspended in 2 hours.\r\n"
        "Sign in immediately with your domain password and OTP code at:\r\n"
        "https://vpn-verify.net0ps-corp.xyz/login?user=engineer\r\n"
        "Failure to act will lock your router console access.\r\n"
    ),
    "02_bec_wire.eml": (
        "From: \"Chief Financial Officer\" <cfo-office@billing-partner.example>\r\n"
        "Reply-To: cfo.urgent.desk@gmail.com\r\n"
        "To: ap-clerk@netops-corp.example\r\n"
        "Subject: Confidential: Urgent Same-Day Wire Transfer Before 3 PM\r\n"
        "Date: Sat, 05 Dec 2026 11:05:00 +0000\r\n"
        "Message-ID: <bec-002@billing-partner.example>\r\n"
        "Authentication-Results: mx1.netops-corp.example; spf=softfail; dkim=none; dmarc=none\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "I am in a board meeting and cannot take phone calls.\r\n"
        "Please process a confidential wire transfer of $48,500 to our new optical vendor account today.\r\n"
        "Reply directly to this email with the confirmation receipt and do not discuss with anyone else.\r\n"
    ),
    "03_benign_netops.eml": (
        "From: NetOps Change Control <noc@netops-corp.example>\r\n"
        "To: netops-team@netops-corp.example\r\n"
        "Subject: Scheduled Maintenance Window: Core BGP Firmware Patch (CHG-4510)\r\n"
        "Date: Sat, 05 Dec 2026 09:00:00 +0000\r\n"
        "Message-ID: <chg-4510@netops-corp.example>\r\n"
        "Authentication-Results: mx1.netops-corp.example; spf=pass smtp.mailfrom=netops-corp.example; dkim=pass header.d=netops-corp.example; dmarc=pass\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Team,\r\n"
        "Reminder: CHG-4510 scheduled maintenance on core-rtr-02 runs Sunday 02:00-04:00 UTC.\r\n"
        "No action is required; rollback procedures are documented in our internal wiki.\r\n"
    ),
}


def run_analyze(eml_path: Path, use_ai: bool, out_json: Path) -> dict:
    cmd = [HL_BIN, "-c", CFG, "analyze", str(eml_path), "--no-intel", "--format", "json", "--output", str(out_json)]
    if not use_ai:
        cmd.append("--no-ai")
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    elapsed = round(time.time() - t0, 2)
    data = json.loads(out_json.read_text(encoding="utf-8")) if out_json.exists() else {}
    return {
        "file": eml_path.name,
        "use_ai": use_ai,
        "returncode": p.returncode,
        "elapsed_seconds": elapsed,
        "verdict": data.get("verdict") or data.get("final_verdict"),
        "score": data.get("score") if "score" in data else data.get("risk_score"),
        "top_keys": sorted(list(data.keys()))[:15],
        "report": data,
        "stderr_tail": p.stderr[-400:],
    }


def main():
    eml_dir = BASE / "lab" / "emails"
    out_dir = BASE / "lab" / "reports"
    eml_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    for name, body in EMLS.items():
        (eml_dir / name).write_text(body, encoding="utf-8")

    ver = subprocess.run([HL_BIN, "--version"], capture_output=True, text=True).stdout.strip()

    s1_rules_only = {}
    s2_hybrid_ollama = {}
    for name in sorted(EMLS.keys()):
        stem = name.replace(".eml", "")
        s1_rules_only[name] = run_analyze(eml_dir / name, use_ai=False, out_json=out_dir / f"{stem}_noai.json")
        s2_hybrid_ollama[name] = run_analyze(eml_dir / name, use_ai=True, out_json=out_dir / f"{stem}_ai.json")

    # Scenario 3: show-prompt redaction check
    p_prompt = subprocess.run(
        [HL_BIN, "-c", CFG, "show-prompt", str(eml_dir / "02_bec_wire.eml")],
        capture_output=True, text=True, timeout=30,
    )
    s3_prompt = {
        "returncode": p_prompt.returncode,
        "prompt_chars": len(p_prompt.stdout),
        "prompt_excerpt": p_prompt.stdout[:900],
    }

    ev = {
        "tool": ver or "hookline 0.1.0",
        "upstream_url": "https://github.com/umairhaider-dev/hookline",
        "upstream_commit": "c1ae8b384507fd10335bf643b619c5717804e40a",
        "llm_model": "llama3.1:8b (local Ollama http://localhost:11434, --no-intel, redaction=always)",
        "scenario_1_rules_only": s1_rules_only,
        "scenario_2_hybrid_ollama": s2_hybrid_ollama,
        "scenario_3_show_prompt_redaction": s3_prompt,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    for k in sorted(EMLS.keys()):
        r1 = s1_rules_only[k]
        r2 = s2_hybrid_ollama[k]
        print(f"{k}: no-ai=({r1['verdict']}, {r1['score']}, {r1['elapsed_seconds']}s) | ai=({r2['verdict']}, {r2['score']}, {r2['elapsed_seconds']}s)")


if __name__ == "__main__":
    main()
