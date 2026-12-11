"""Generate synthetic RFC 5737 forensic CSV logs (incident + clean baseline) and run
ApexHunter offline with DuckDB + local Ollama (llama3.1:8b).

Documents the real upstream bug in bogdanticu88/ApexHunter commit 3403259
(DataLoader.load_all() missing `return self.conn` on line 38), then applies a
clean runtime shim so AutonomousEngine executes all 3 DuckDB + Ollama steps end-to-end.
"""
import csv
import json
import os
import subprocess
import time
from pathlib import Path

from apexhunter.loader import DataLoader
from apexhunter.engine import AutonomousEngine
from apexhunter.reporter import Reporter

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-apexhunter-scenarios.json"
PLAYBOOK = str(BASE / "lab" / "beacon_to_breach.yaml")
AH_BIN = os.path.expanduser("~/remake-apexhunter-venv/bin/apexhunter")


def write_csv(path: Path, headers: list, rows: list):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)


def build_datasets():
    inc_dir = BASE / "lab" / "data_incident"
    cln_dir = BASE / "lab" / "data_clean"

    benign_dns = [
        ["2026-12-05T08:00:01Z", "198.51.100.10", "ntp.corp.example", "A", "NOERROR"],
        ["2026-12-05T08:01:05Z", "198.51.100.11", "git.corp.example", "A", "NOERROR"],
        ["2026-12-05T08:02:10Z", "198.51.100.12", "docs.corp.example", "A", "NOERROR"],
        ["2026-12-05T08:03:15Z", "198.51.100.10", "pkg.corp.example", "A", "NOERROR"],
    ]
    beacon_dns = [
        ["2026-12-05T08:10:00Z", "198.51.100.42", "xk92m-sync01.c2-sim.example", "A", "NOERROR"],
        ["2026-12-05T08:11:00Z", "198.51.100.42", "qz74p-sync02.c2-sim.example", "A", "NOERROR"],
        ["2026-12-05T08:12:00Z", "198.51.100.42", "vn18t-sync03.c2-sim.example", "A", "NOERROR"],
        ["2026-12-05T08:13:00Z", "198.51.100.42", "bm63w-sync04.c2-sim.example", "A", "NOERROR"],
        ["2026-12-05T08:14:00Z", "198.51.100.42", "dr85k-sync05.c2-sim.example", "A", "NOERROR"],
        ["2026-12-05T08:15:00Z", "198.51.100.42", "lp41j-sync06.c2-sim.example", "A", "NOERROR"],
        ["2026-12-05T08:16:00Z", "198.51.100.42", "hf29c-sync07.c2-sim.example", "A", "NOERROR"],
    ]

    benign_sysmon = [
        ["2026-12-05T08:00:05Z", "198.51.100.10", "wkstn-ops-01", "explorer.exe", "chrome.exe", "chrome.exe https://docs.corp.example", "192.0.2.10", "443"],
    ]
    incident_sysmon = [
        ["2026-12-05T08:09:50Z", "198.51.100.42", "wkstn-fin-42", "winword.exe", "powershell.exe", "powershell.exe -nop -w hidden -enc SQBFAFgA", "203.0.113.77", "8443"],
        ["2026-12-05T08:09:58Z", "198.51.100.42", "wkstn-fin-42", "powershell.exe", "beacon_agent.exe", "C:\\Users\\Public\\beacon_agent.exe --interval 60", "203.0.113.77", "8443"],
    ]

    dns_hdr = ["timestamp", "src_ip", "query", "qtype", "rcode"]
    sys_hdr = ["timestamp", "src_ip", "hostname", "parent_image", "image", "command_line", "dest_ip", "dest_port"]

    write_csv(inc_dir / "dns_events.csv", dns_hdr, benign_dns + beacon_dns)
    write_csv(inc_dir / "sysmon_logs.csv", sys_hdr, benign_sysmon + incident_sysmon)

    write_csv(cln_dir / "dns_events.csv", dns_hdr, benign_dns)
    write_csv(cln_dir / "sysmon_logs.csv", sys_hdr, benign_sysmon)
    return inc_dir, cln_dir


def run_engine_shimmed(label: str, data_dir: Path, out_json: Path, out_md: Path) -> dict:
    # Apply 1-line runtime shim for upstream loader.py:38 missing `return self.conn`
    _orig = DataLoader.load_all

    def _fixed_load_all(self):
        _orig(self)
        return self.conn

    DataLoader.load_all = _fixed_load_all
    try:
        t0 = time.time()
        eng = AutonomousEngine(playbook_path=PLAYBOOK, data_dir=str(data_dir), model="llama3.1:8b")
        results = eng.run()
        elapsed = round(time.time() - t0, 2)
        rep = Reporter(eng.playbook, results)
        rep.export_json(str(out_json))
        rep.export_markdown(str(out_md))
        md_text = out_md.read_text(encoding="utf-8") if out_md.exists() else ""
        steps_summary = []
        for r in results:
            steps_summary.append({
                "step_id": r.get("step_id"),
                "hits_count": r.get("hits_count"),
                "llm_analysis": r.get("llm_analysis"),
            })
        return {
            "label": label,
            "elapsed_seconds": elapsed,
            "steps_executed": len(results),
            "steps_summary": steps_summary,
            "context_vars": eng.context,
            "md_report_chars": len(md_text),
            "md_excerpt": md_text[:1800],
        }
    finally:
        DataLoader.load_all = _orig


def main():
    inc_dir, cln_dir = build_datasets()
    out_dir = BASE / "lab" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Scenario 0: Reproduce unmodified upstream CLI bug (loader.py:38 missing return self.conn)
    p0 = subprocess.run(
        [AH_BIN, "run", "-p", PLAYBOOK, "-d", str(inc_dir), "-m", "llama3.1:8b"],
        capture_output=True, text=True, timeout=60,
    )
    s0_upstream_bug = {
        "returncode": p0.returncode,
        "stderr_error": p0.stderr.strip()[-400:],
        "root_cause": "apexhunter/loader.py:38 DataLoader.load_all() omits `return self.conn` when data_dir exists",
    }

    # Scenario 1 & 2: Full 3-step DuckDB + local Ollama execution with 1-line runtime shim
    s1 = run_engine_shimmed("incident_beacon_to_breach", inc_dir, out_dir / "incident.json", out_dir / "incident.md")
    s2 = run_engine_shimmed("clean_baseline_zero_hits", cln_dir, out_dir / "clean.json", out_dir / "clean.md")

    ev = {
        "tool": "ApexHunter (bogdanticu88/ApexHunter)",
        "upstream_url": "https://github.com/bogdanticu88/ApexHunter",
        "upstream_commit": "340325973895c3ce04c3f9ffda29c48fc5021693",
        "llm_model": "llama3.1:8b (local Ollama http://127.0.0.1:11434)",
        "scenario_0_upstream_bug": s0_upstream_bug,
        "scenario_1_incident": s1,
        "scenario_2_clean_baseline": s2,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2, default=str), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("S0 bug:", s0_upstream_bug["stderr_error"][:120])
    print("S1 steps:", s1["steps_executed"], "elapsed:", s1["elapsed_seconds"], "vars:", s1["context_vars"], "md_chars:", s1["md_report_chars"])
    print("S2 steps:", s2["steps_executed"], "elapsed:", s2["elapsed_seconds"], "hits:", [x["hits_count"] for x in s2["steps_summary"]])


if __name__ == "__main__":
    main()
