#!/usr/bin/env python3
"""Run gpt-researcher (github.com/assafelovic/gpt-researcher) in LOCAL-DOCS mode over a small
SYNTHETIC corpus, with NO live web search, so the run is reproducible and safe.

DISCLOSED SHIM: gpt-researcher's local mode normally does one optional web query to *seed* its
sub-question planning. To guarantee zero live web access, we neutralize ONLY that seed
(_get_initial_search_results -> []). Everything else is unchanged: the LLM still plans the
sub-questions, and all retrieval is real embedding-ranking over the local corpus files."""
import asyncio, os, json
os.environ["DOC_PATH"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")

from gpt_researcher import GPTResearcher
from gpt_researcher.skills.researcher import ResearchConductor

# --- disclosed shim: force local-only (no web seed for planning) ---
async def _no_web_seed(self, query, query_domains=None):
    return []
ResearchConductor._get_initial_search_results = _no_web_seed

QUERY = ("Compare OSPF and IS-IS as the interior gateway protocol for a new campus core network. "
         "Weigh convergence, scalability, IPv6/dual-stack support, multivendor interoperability, "
         "operational familiarity, extensibility, and security, then recommend one with justification.")

async def main():
    print("="*72)
    print("RESEARCH AGENT: gpt-researcher (LOCAL-DOCS mode, NO web search)")
    print("Corpus:", os.environ["DOC_PATH"])
    print("Files:", ", ".join(sorted(os.listdir(os.environ["DOC_PATH"]))))
    print("Query:", QUERY)
    print("="*72, flush=True)
    r = GPTResearcher(query=QUERY, report_type="research_report",
                      report_source="local", verbose=True)
    await r.conduct_research()
    report = await r.write_report()
    try:    sources = r.get_source_urls()
    except Exception: sources = r.get_research_sources()
    os.makedirs("out", exist_ok=True)
    open("out/report.md", "w").write(report)
    json.dump(sources, open("out/sources.json", "w"), indent=1)
    print("\n--- SOURCES / CITATIONS (local corpus files the report drew on) ---", flush=True)
    for s in sources: print("  ", s, flush=True)
    print(f"\n--- FINAL CITED REPORT ({len(report)} chars) -> out/report.md ---\n", flush=True)
    print(report, flush=True)

asyncio.run(main())
