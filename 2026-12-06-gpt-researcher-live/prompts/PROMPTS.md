# Prompts & Runtime Configuration (Execution Order)

This document lists every prompt, shaping parameter, and negative test input used in the GPT Researcher local-only live lab, in exact execution order.

---

## 1. Main Research Query (`lab/run_research.py` — `DEFAULT_QUERY`)

Passed directly to `GPTResearcher(query=query, report_type="research_report", report_source="local", verbose=True)`:

```text
Using only the local Northbridge Campus Network documents, write a concise network-engineering decision brief comparing OSPF and IS-IS for the Northbridge Campus Network and recommending which IGP to adopt. Cite the exact local source filenames (for example campus-topology.txt, ospf-assessment.txt, isis-assessment.txt, ops-and-sla-requirements.txt, hardware-and-licensing.txt) for every key metric and hardware or licensing fact, and end with a References section listing only the local filenames used.
```

---

## 2. Prompt-Shaping Environment & Runtime Config (`lab/run_research.py`)

Applied before importing and invoking `GPTResearcher` to keep execution strictly local, suppress `qwen3:8b` thinking tokens, and bound report length on CPU-only hardware:

```env
OLLAMA_BASE_URL=http://127.0.0.1:11434
FAST_LLM=ollama:qwen3:8b
SMART_LLM=ollama:qwen3:8b
STRATEGIC_LLM=ollama:qwen3:8b
EMBEDDING=ollama:nomic-embed-text
REPORT_SOURCE=local
DOC_PATH=<CORPUS_DIR>
RETRIEVER=duckduckgo
LLM_KWARGS={"reasoning": false}
MAX_ITERATIONS=2
MAX_SUBTOPICS=2
TOTAL_WORDS=350
FAST_TOKEN_LIMIT=1500
SMART_TOKEN_LIMIT=2000
STRATEGIC_TOKEN_LIMIT=1500
SUMMARY_TOKEN_LIMIT=400
CURATE_SOURCES=false
TEMPERATURE=0.2
```

Runtime retriever override applied before `conduct_research()`:

```python
researcher.retrievers = [NoOpRetriever]
```

This intercepts the single initial search call made by `plan_research()` (`noop_retriever_intercepts: 1`) so `web_searches_executed` remains `0`.

---

## 3. Observed Internal LLM Call Sequence (`evidence/demo_run.log` & `evidence/timings.json`)

GPT Researcher (`0.17.0`) executed three internal `ollama:qwen3:8b` calls for the query above:

1. **Call #1 — Agent Selection (`_agenerate`, `45.31s`, `2` prompt messages, `539` chars out, `had_think_tags: false`)**
   - Selected persona: `Network Engineering Agent`.
2. **Call #2 — Research Sub-Query Planning (`_agenerate`, `15.557s`, `1` prompt message, `169` chars out, `had_think_tags: false`)**
   - Generated local research sub-queries:
     - `Compare OSPF and IS-IS for Northbridge Campus Network using local documents`
     - `Recommend OSPF or IS-IS for Northbridge Campus Network based on local assessment files`
   - Followed by the original query as the third local context pass.
3. **Call #3 — Final Cited Report Writing (`_astream`, `300.301s`, `2` prompt messages, `3,678` chars out, `had_think_tags: false`)**
   - Produced the 462-word Markdown decision brief saved to `outputs/brief.md` (captured in `evidence/brief.md`).

---

## 4. Negative Citation-Verification Test Inputs

### 4a. On-Camera / Evidence Negative Case (`lab/ONCAMERA.md`, `evidence/citation_report_negative.json`)

Appended to a temporary copy of `outputs/brief.md` before running `verify_citations.py`:

```markdown
- fake-bgp-study.txt
- https://example.com/ospf-guide
```

Observed verifier result: `FAIL` (exit code `1`), flagging `fake-bgp-study.txt` (`not_found_in_corpus`) and `https://example.com/ospf-guide` (`external_url_in_local_mode`).

### 4b. Automated Test Suite Negative Case (`tests/run_checks.sh` — Check 09)

Appended to a temporary copy of `outputs/brief.md` inside `tests/run_checks.sh`:

```markdown
- bogus-bgp-study.txt
- https://example.invalid/ospf-external-guide
```

Observed verifier result: `FAIL` (exit code `1`), flagging both the nonexistent local filename (`not_found_in_corpus`) and the external URL (`external_url_in_local_mode`).
