#!/usr/bin/env python3
"""Attack-surface recon agent: a gpt-4.1 LLM agent that drives ProjectDiscovery's nuclei
(github.com/projectdiscovery/nuclei) to map a small SYNTHETIC loopback attack surface, triage
and prioritize the exposures it finds, and write an exposure report with remediation.

Scope is LAB-ONLY: the three loopback .test/.example services on ports 8081/8082/8083. The
run_nuclei tool hard-scopes nuclei to exactly those URLs, excludes any port-overriding template
(novnc), and drops anything that isn't on a lab port - so nothing off the lab is ever reported.
nuclei's findings are 100% real captured output; only the target services are synthetic."""
import json, subprocess, os, sys, tempfile, textwrap
from openai import OpenAI

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = [
    "http://shop.example.test:8081",
    "http://api.example.test:8082",
    "http://admin.corp.example:8083",
]
LAB_PORTS = {"8081", "8082", "8083"}
NUCLEI = os.path.expanduser("~/go/bin/nuclei")
TEMPLATES = os.path.expanduser("~/nuclei-templates")
GROUP_DIRS = {
    "tech":      ["http/technologies/"],
    "exposures": ["http/exposures/configs/", "http/exposures/apis/"],
    "panels":    ["http/exposed-panels/"],
}
client = OpenAI()
MODEL = "gpt-4.1"

def log(s=""):
    print(s, flush=True)

def run_nuclei(groups, severity=None):
    """Run REAL nuclei against the lab targets, scoped to the given template groups."""
    tfile = os.path.join(ROOT, "out", "targets.txt")
    with open(tfile, "w") as f:
        f.write("\n".join(TARGETS) + "\n")
    cmd = [NUCLEI, "-silent", "-nc", "-l", tfile, "-eid", "novnc-login-panel",
           "-jsonl", "-duc", "-no-interactsh"]
    for g in groups:
        for d in GROUP_DIRS.get(g, []):
            cmd += ["-t", d]
    if severity:
        cmd += ["-severity", ",".join(severity)]
    out = os.path.join(ROOT, "out", "agent_nuclei.jsonl")
    if os.path.exists(out):
        os.remove(out)
    cmd += ["-o", out]
    subprocess.run(cmd, cwd=TEMPLATES, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=300)
    findings = []
    if os.path.exists(out):
        for line in open(out):
            d = json.loads(line)
            if d.get("port") not in LAB_PORTS:   # hard lab-scope guard
                continue
            info = d.get("info", {})
            findings.append({
                "id": d.get("template-id"),
                "name": info.get("name"),
                "severity": info.get("severity"),
                "tags": info.get("tags"),
                "cwe": (info.get("classification") or {}).get("cwe-id"),
                "host": d.get("host"),
                "matched_at": d.get("matched-at", d.get("url")),
                "extracted": d.get("extracted-results"),
            })
    return findings

TOOLS = [{
    "type": "function",
    "function": {
        "name": "run_nuclei",
        "description": "Run ProjectDiscovery nuclei against the in-scope lab targets, scoped to one "
                       "or more template groups, and return the findings. Groups: 'tech' (technology/"
                       "version/EOL detection for surface mapping), 'exposures' (leaked config/.env/"
                       ".git and exposed API docs), 'panels' (exposed admin/management panels). "
                       "Results are already filtered to the lab scope.",
        "parameters": {
            "type": "object",
            "properties": {
                "groups": {"type": "array", "items": {"type": "string",
                           "enum": ["tech", "exposures", "panels"]},
                           "description": "Template groups to run."},
                "severity": {"type": "array", "items": {"type": "string"},
                             "description": "Optional severity filter, e.g. ['high','critical']."},
            },
            "required": ["groups"],
        },
    },
}]

SYSTEM = textwrap.dedent("""\
    You are a web attack-surface reconnaissance analyst. Your ONLY authorized scope is a small
    lab environment of three loopback web services (synthetic, documentation-range data):
      - http://shop.example.test:8081
      - http://api.example.test:8082
      - http://admin.corp.example:8083
    You never touch anything outside this scope. Your scanner is ProjectDiscovery's nuclei,
    available through the run_nuclei tool (already hard-scoped to the lab).

    Work in phases and narrate your reasoning briefly as you go:
      1. MAP the surface: run the 'tech' group to fingerprint each service, its server banner,
         and software versions. Note anything outdated or end-of-life.
      2. FIND exposures: run the 'exposures' and 'panels' groups to detect leaked files,
         exposed API docs, and exposed management panels.
      3. TRIAGE: de-duplicate findings that describe the same underlying issue (e.g. two
         templates matching the same leaked .env file = ONE issue). Call out any finding that
         is purely informational fingerprinting versus a real exposure.
      4. PRIORITIZE by real-world risk (leaked secrets/credentials and source metadata rank
         highest; exposed panels and outdated software next; informational disclosure lower).
      5. Write a final EXPOSURE REPORT in markdown with: a one-paragraph executive summary, a
         prioritized findings table (Priority | Host | Issue | Severity | Evidence), then a
         per-finding section with Impact and concrete Remediation steps. Keep secrets redacted.

    When you have written the full report, stop (do not call any more tools).
    """)

def main():
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": "Assess the lab attack surface and produce the exposure report."}]
    log("="*70)
    log("ATTACK-SURFACE RECON AGENT  (gpt-4.1 driving ProjectDiscovery nuclei)")
    log("Scope: 3 synthetic loopback services (.test/.example). Lab only.")
    log("="*70)
    for turn in range(8):
        resp = client.chat.completions.create(model=MODEL, messages=messages,
                                               tools=TOOLS, temperature=0.2)
        msg = resp.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))
        if msg.content:
            log("\n[agent] " + msg.content.strip())
        if not msg.tool_calls:
            log("\n" + "="*70 + "\n[agent] FINAL EXPOSURE REPORT above. Done.")
            open(os.path.join(ROOT, "out", "exposure_report.md"), "w").write(msg.content or "")
            break
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments)
            log(f"\n[tool-call] run_nuclei(groups={args.get('groups')}"
                + (f", severity={args['severity']}" if args.get('severity') else "") + ")")
            findings = run_nuclei(args.get("groups", []), args.get("severity"))
            log(f"[nuclei] {len(findings)} in-scope finding(s):")
            for fdg in findings:
                ex = f"  extracted={fdg['extracted']}" if fdg.get("extracted") else ""
                log(f"    - [{fdg['severity']}] {fdg['id']}  @ {fdg['matched_at']}{ex}")
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": json.dumps(findings)})
    else:
        log("[warn] hit turn limit")

if __name__ == "__main__":
    main()
