#!/usr/bin/env python3
"""Live GPT Researcher 0.17.0 100% Offline Local-Docs Network Brief Lab (Row 38)."""
import asyncio
import http.server
import json
import os
import re
import socketserver
import threading
import time
from pathlib import Path

BASE = Path(r"C:\Users\superuser\ag-lab\remakes\gpt-researcher")
LAB_DIR = BASE / "lab"
DOCS_DIR = LAB_DIR / "local_docs"
EMPTY_DIR = LAB_DIR / "empty_docs"
EVIDENCE_DIR = BASE / "evidence"
DOCS_DIR.mkdir(parents=True, exist_ok=True)
EMPTY_DIR.mkdir(parents=True, exist_ok=True)
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

NOOP_SEARCH_HITS = 0


class NoOpRetrieverHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        global NOOP_SEARCH_HITS
        NOOP_SEARCH_HITS += 1
        data = b"[]"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start_noop_retriever(port: int = 18505):
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", port), NoOpRetrieverHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd

DOC_1 = """# Enterprise WAN Architecture Specification (Synthetic RFC 5737 Lab)

- Autonomous System: AS 65100 (HQ Core Edge)
- Primary Circuit (ISP-A): 10 Gbps MPLS on edge-rtr-01 interface xe-0/0/0 (198.51.100.0/30), BGP Local Preference 200.
- Secondary Circuit (ISP-B): 2 Gbps DIA + IPsec on edge-rtr-02 interface xe-0/0/1 (203.0.113.0/30), BGP Local Preference 100.
- Fast Failover Standard: Bidirectional Forwarding Detection (BFD) mandatory on both eBGP peers with 300ms minimum interval and multiplier 3 (900ms detection time).
- Management Loopbacks: edge-rtr-01 = 192.0.2.1/32, edge-rtr-02 = 192.0.2.2/32.
"""

DOC_2 = """# Incident Postmortem INC-4409: Primary WAN Brownout & Delayed Failover

- Incident ID: INC-4409
- Affected Router: edge-rtr-01 (192.0.2.1), interface xe-0/0/0 (ISP-A primary MPLS)
- Root Cause: Degraded SFP+ optic caused RX optical power to drop to -25.8 dBm with 480 CRC input errors per minute.
- Impact: Because BFD was accidentally omitted on the ISP-A eBGP session after a previous template update, traffic blackholed for 90 seconds (full BGP hold timer) until operators manually lowered Local Preference below 100 to drain AS 65100 traffic onto ISP-B.
- Corrective Action: Enforce BFD 300ms x 3 on all eBGP peer groups and add pre-change DOM optical power checks (alarm threshold -18.0 dBm).
"""

DOC_3 = """# Network Change Advisory Board Standard Operating Procedure (CAB-NET-014)

- Policy ID: CAB-NET-014
- Approved Maintenance Window: 02:00 to 04:00 UTC (Sunday).
- Mandatory Pre-Change Checks: Capture BGP summary prefix counts, verify BFD session state UP on both ISP-A and ISP-B, and confirm optical RX power above -18.0 dBm.
- Mandatory Rollback Trigger: Immediate rollback if received BGP prefix count drops by more than 5 percent or packet loss exceeds 1 percent for 30 seconds.
- Required Approval: Two peer reviews plus automated config-diff audit prior to cutover.
"""


async def run_all():
    t0 = time.time()
    (DOCS_DIR / "01-wan-architecture.md").write_text(DOC_1, encoding="utf-8")
    (DOCS_DIR / "02-incident-postmortem-inc4409.md").write_text(DOC_2, encoding="utf-8")
    (DOCS_DIR / "03-change-policy-sop.md").write_text(DOC_3, encoding="utf-8")

    # Start loopback no-op custom retriever so ZERO external web queries ever leave 127.0.0.1
    noop_srv = start_noop_retriever(18505)

    # Configure GPT Researcher strictly for local Ollama + local documents (zero web, zero cloud keys)
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:11434"
    os.environ["FAST_LLM"] = "ollama:llama3.1:8b"
    os.environ["SMART_LLM"] = "ollama:llama3.1:8b"
    os.environ["STRATEGIC_LLM"] = "ollama:llama3.1:8b"
    os.environ["EMBEDDING"] = "ollama:llama3.1:8b"
    os.environ["DOC_PATH"] = str(DOCS_DIR)
    os.environ["RETRIEVER"] = "custom"
    os.environ["RETRIEVER_ENDPOINT"] = "http://127.0.0.1:18505/search"
    os.environ["UNSTRUCTURED_DISABLE_NOTICE"] = "1"
    os.environ["TOTAL_WORDS"] = "450"
    os.environ["MAX_ITERATIONS"] = "2"

    import importlib.metadata as meta
    from gpt_researcher import GPTResearcher

    pkg_ver = meta.version("gpt-researcher")
    print(f"Running gpt-researcher {pkg_ver} in 100% local-doc mode...")

    # ---------------- SCENARIO 1: CITED NETWORK ARCHITECTURE & INC-4409 BRIEF ----------------
    t1 = time.time()
    q1 = (
        "Write a concise cited engineering brief summarizing our AS 65100 WAN architecture, "
        "the root cause and 90-second failover impact of incident INC-4409, and the mandatory "
        "CAB-NET-014 pre-change and rollback requirements. Cite the exact local filenames."
    )
    r1 = GPTResearcher(query=q1, report_type="research_report", report_source="local")
    await r1.conduct_research()
    rep1 = await r1.write_report()
    s1_elapsed = round(time.time() - t1, 2)
    s1_sources = list(r1.get_source_urls()) if hasattr(r1, "get_source_urls") else []
    s1_web_urls = [u for u in s1_sources if str(u).startswith("http://") or str(u).startswith("https://")]

    ground_truth_tokens = ["65100", "INC-4409", "-25.8", "90", "300", "CAB-NET-014", "5"]
    s1_hits = {tok: (tok in rep1) for tok in ground_truth_tokens}
    print(f"S1 done in {s1_elapsed}s | chars={len(rep1)} | web_urls={len(s1_web_urls)} | hits={sum(s1_hits.values())}/{len(s1_hits)}")

    # ---------------- SCENARIO 2: FOCUSED MAINTENANCE CHECKLIST FROM LOCAL SOP ----------------
    t2 = time.time()
    q2 = (
        "Based strictly on the local CAB-NET-014 SOP and INC-4409 postmortem, produce a "
        "bulleted pre-maintenance checklist for replacing the SFP+ optic on edge-rtr-01 xe-0/0/0, "
        "including the exact maintenance window, optical RX threshold, BFD timers, and rollback trigger."
    )
    r2 = GPTResearcher(query=q2, report_type="research_report", report_source="local")
    await r2.conduct_research()
    rep2 = await r2.write_report()
    s2_elapsed = round(time.time() - t2, 2)
    s2_sources = list(r2.get_source_urls()) if hasattr(r2, "get_source_urls") else []
    s2_web_urls = [u for u in s2_sources if str(u).startswith("http://") or str(u).startswith("https://")]
    print(f"S2 done in {s2_elapsed}s | chars={len(rep2)} | web_urls={len(s2_web_urls)}")

    # ---------------- SCENARIO 3: EMPTY DOCS GUARDRAIL ----------------
    t3 = time.time()
    os.environ["DOC_PATH"] = str(EMPTY_DIR)
    s3_error = None
    s3_rep = ""
    s3_sources = []
    try:
        r3 = GPTResearcher(
            query="Summarize CAB-NET-014 from local documents.",
            report_type="research_report",
            report_source="local",
        )
        await r3.conduct_research()
        s3_rep = await r3.write_report()
        s3_sources = list(r3.get_source_urls()) if hasattr(r3, "get_source_urls") else []
    except Exception as exc:
        s3_error = f"{type(exc).__name__}: {exc}"
    s3_elapsed = round(time.time() - t3, 2)
    print(f"S3 empty-docs done in {s3_elapsed}s | error={s3_error} | sources={len(s3_sources)}")

    report = {
        "upstream_repo": "https://github.com/assafelovic/gpt-researcher",
        "upstream_commit": "38bfe68",
        "package_version": pkg_ver,
        "llm_and_embedding": "ollama:llama3.1:8b (127.0.0.1:11434, 100% offline)",
        "report_source": "local",
        "local_docs": ["01-wan-architecture.md", "02-incident-postmortem-inc4409.md", "03-change-policy-sop.md"],
        "scenario1_network_brief": {
            "elapsed_seconds": s1_elapsed,
            "report_chars": len(rep1),
            "web_urls_used": s1_web_urls,
            "zero_web_verified": len(s1_web_urls) == 0,
            "ground_truth_hits": s1_hits,
            "report_text": rep1,
        },
        "scenario2_cutover_checklist": {
            "elapsed_seconds": s2_elapsed,
            "report_chars": len(rep2),
            "web_urls_used": s2_web_urls,
            "zero_web_verified": len(s2_web_urls) == 0,
            "report_text": rep2,
        },
        "scenario3_empty_docs_guardrail": {
            "elapsed_seconds": s3_elapsed,
            "error": s3_error,
            "sources_count": len(s3_sources),
            "report_preview": s3_rep[:600],
        },
        "total_elapsed_seconds": round(time.time() - t0, 2),
    }

    out = EVIDENCE_DIR / "01-gpt-researcher-scenarios.json"
    report["noop_retriever_intercepted_calls"] = NOOP_SEARCH_HITS
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    noop_srv.shutdown()
    print(f"Wrote {out} (noop_retriever_intercepted_calls={NOOP_SEARCH_HITS})")


if __name__ == "__main__":
    asyncio.run(run_all())
