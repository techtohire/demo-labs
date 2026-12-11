# GPT Researcher — an autonomous research agent writes a CITED OSPF-vs-IS-IS campus-core brief from a LOCAL corpus (no web), then we verify every citation maps to a real file

Companion lab for the Network Technician video: https://youtu.be/D6x5jM4K91M

- Upstream project: https://github.com/assafelovic/gpt-researcher
- Upstream source copy: `upstream/gpt-researcher/` (copied from https://github.com/assafelovic/gpt-researcher at commit `38bfe6814ef48dd9b8787b5f851a3c18236848ef`; default-branch HEAD at staging (the demo used pip release gpt-researcher 0.17.0; no matching git tag; exact commit not recorded))
- Pinned ref: `38bfe6814ef48dd9b8787b5f851a3c18236848ef`

## What the demo does

Can an AI research agent write a report you can actually audit? In this video, the open-source research agent GPT Researcher writes a cited, decision-ready network-engineering brief entirely from a local corpus of documents - with no live web search at all - and then we verify that every single citation maps to a real source file.

The task: compare OSPF and IS-IS as the interior gateway protocol for a new campus core, weighing convergence, scalability, IPv6/dual-stack support, multivendor interoperability, operational familiarity, extensibility, and security, then recommend one with justification. You'll watch the agent plan its own sub-questions, retrieve the relevant passages from the local documents by semantic similarity, and write a structured report where nearly every claim is cited back to a source. Then a simple check confirms all of the inline citations resolve to real files in the corpus - no invented sources.

Running over local documents only makes the whole thing reproducible and safe: there's no network dependency and nothing leaves the machine. For a network or security team, that's the point - a research agent that reasons over your own design standards, RFC excerpts, and post-mortems, with auditable citations.

GPT Researcher is an open-source autonomous research agent: given a question, it decomposes it into sub-questions, gathers evidence for each, and synthesizes a long-form cited report. Its evidence source is pluggable - the live web, or a local-documents mode.

Disclosures: the corpus is a small set of self-written synthetic notes plus short public-domain RFC excerpts (nothing proprietary). To guarantee zero web access, one optional step - the single web query GPT Researcher normally uses only to seed its planning - was disabled; everything else, the planning, retrieval, and the cited report, is the agent's real output over the local files.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- No Docker. OPENAI_API_KEY (box injects it); default gpt-4-class models + OpenAI embeddings. `pip install gpt-researcher`

### Install steps (as used in the demo)

Install the upstream project following its README: https://github.com/assafelovic/gpt-researcher

### Versions recorded

- Upstream: `38bfe6814ef48dd9b8787b5f851a3c18236848ef` (default-branch HEAD at staging (the demo used pip release gpt-researcher 0.17.0; no matching git tag; exact commit not recorded))
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab + agent)**

1. Corpus (SYNTHETIC + public-domain, self-written; no proprietary data) — 6 markdown files in corpus/:
   01-campus-core-design-requirements.md (numbered reqs R1-R7: sub-second convergence, ~300-router growth, dual-stack,
   multivendor, operational familiarity, extensibility, auth), 02-ospf-overview.md (synthetic summary + a short PUBLIC
   RFC 2328 excerpt), 03-isis-overview.md (synthetic + short PUBLIC RFC 1195 excerpt), 04-convergence-and-scalability.md,
   05-operational-and-security.md, 06-recommendation-framework.md (deliberately does NOT pre-decide the answer).
2. run_research.py: sets DOC_PATH=corpus; GPTResearcher(query, report_type="research_report", report_source="local",
   verbose=True); await conduct_research(); await write_report(); saves out/report.md. Capture the whole session
   (plan + per-sub-question retrieval + report) to out/research_run.log.
3. verify_citations.py: regex every ](NN-*.md) link out of report.md and assert each maps to a real file in corpus/.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/gpt-researcher/`: copy of the upstream repository (no `.git`) at `38bfe6814ef48dd9b8787b5f851a3c18236848ef`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `gpt-researcher/evals/simple_evals/problems/Simple QA Test Set.csv`
