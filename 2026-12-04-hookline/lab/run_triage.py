"""Drive the REAL phish-triage-agent (ClaudeInvestigator + ClaudeCritic) end-to-end.

LLM: routed to OpenAI gpt-4.1 via a local LiteLLM proxy that speaks the Anthropic
     Messages API, so the agent's unmodified anthropic client talks to gpt-4.1.
Enrichment: a LOCAL MOCK threat-intel feed (no network, no URL is ever fetched).
            The agent's ToolBox still only allows indicators the parser extracted.
"""
import json, sys
from phishtriage.pipeline import Pipeline
from phishtriage.review import FileQueueSink
from phishtriage.report import render_markdown
from phishtriage.models import EnrichmentResult

class LabMockProvider:
    """Synthetic, fully-local stand-in for VirusTotal/RDAP. DISCLOSED as a mock.
    Returns canned intel for lab indicators only; performs no network calls."""
    name = "mock-intel(local)"
    def _r(self, ind, itype, verdict, note):
        return [EnrichmentResult(indicator=ind, indicator_type=itype, provider=self.name,
                                 verdict=verdict, details={"note": note, "source": "local mock feed (no external lookup)"})]
    def lookup_url(self, url):
        if "n0rthwind-traders.test" in url:
            return self._r(url,"url","malicious","mock feed: URL on domain flagged as credential-harvesting")
        return self._r(url,"url","unknown","mock feed: no intel; URL not fetched")
    def lookup_domain(self, domain):
        d=domain.lower()
        if d=="n0rthwind-traders.test":
            return self._r(d,"domain","malicious","mock feed: registered 2 days ago; lookalike credential-phishing kit")
        if d=="mail-support-team.test":
            return self._r(d,"domain","suspicious","mock feed: disposable mail domain, no sending reputation")
        if d=="consultant-mail.test" or d=="secure-reply-desk.test":
            return self._r(d,"domain","suspicious","mock feed: newly-seen domain, no corporate affiliation")
        if d.endswith("northwind-traders.example"):
            return self._r(d,"domain","clean","mock feed: established corporate domain")
        return self._r(d,"domain","unknown","mock feed: no intel")
    def lookup_hash(self, sha256):
        return self._r(sha256,"hash","unknown","mock feed: no intel")

def main(emls):
    sink = FileQueueSink("authoritative/review_queue")
    pipe = Pipeline(sink=sink, offline=False, provider=LabMockProvider())
    for path in emls:
        print(f"\n################ TRIAGE {path} ################", flush=True)
        case = pipe.run(path)
        print(f"  case_id={case.case_id}  final={case.final_verdict.value}  priority={case.priority}"
              f"  needs_attention={case.needs_attention}")
        print(f"  agent verdict={case.triage.verdict.value} conf={case.triage.confidence:.2f}")
        print("  --- tool calls the agent made ---")
        for tc in case.tool_calls:
            print(f"    [{tc.agent}] {tc.tool}({json.dumps(tc.input)}) ok={tc.ok}" + (f" err={tc.error}" if not tc.ok else ""))
        print("  --- enrichment (mock feed) ---")
        for e in case.enrichments:
            print(f"    {e.indicator_type} {e.indicator} -> {e.verdict}  ({e.details.get('note')})")
        print("  --- critic ---")
        if case.critic:
            print(f"    agrees={case.critic.agrees} suggested={case.critic.suggested_verdict.value if case.critic.suggested_verdict else '-'}")
            print(f"    {case.critic.rationale}")
        out = f"authoritative/report-{case.case_id}.md"
        open(out,"w").write(render_markdown(case))
        print("  wrote", out)

if __name__ == "__main__":
    main(sys.argv[1:])
