# GPT Researcher Local-Only Live Lab (NetOps Edition)

This lab runs upstream [GPT Researcher](https://github.com/assafelovic/gpt-researcher) strictly offline against a local document corpus using local Ollama models—zero cloud API keys and zero outbound web searches—then verifies that every citation in the generated brief maps to a real local source file.

## What GPT Researcher Is & Our NetOps Angle

[GPT Researcher](https://github.com/assafelovic/gpt-researcher) is an open-source research agent that chooses a domain persona, plans sub-queries, gathers source context, and writes a cited Markdown report.

In this hands-on network-engineering lab, we constrain GPT Researcher to a **5-file local document corpus** (`lab/corpus/*.txt`) describing a fictional routing decision—**OSPF vs. IS-IS for the Northbridge Campus Network** (using only RFC 5737 / RFC 3849 documentation ranges, private ASNs, `.campus.example` names, and fictional hardware models). After GPT Researcher produces `brief.md`, our standalone verifier (`lab/verify_citations.py`) parses every Markdown link, filename reference, URL, and References entry in the brief and confirms that every citation maps to an actual file in `lab/corpus/`, flagging hallucinated filenames or external URLs with a non-zero exit code.

Upstream source is installed directly from PyPI and pinned—never copied or vendored into this repository.

## Pinned Versions & Lab Environment

Recorded from `lab/requirements.txt` and `evidence/versions.txt` inside the Ubuntu 24.04 lab vee em (8 vCPUs, 15 GiB RAM, CPU-only):

| Component | Exact Version / Detail |
| :--- | :--- |
| Python | `3.12.3` |
| `gpt-researcher` | `0.17.0` |
| `langchain-ollama` | `1.2.0` |
| `ollama` (Python client) | `0.6.5` |
| `langchain-community` | `0.4.2` |
| `langchain-core` | `1.9.2` |
| `python-dotenv` | `1.2.4` |
| Ollama server | `0.40.21` on `http://127.0.0.1:11434` (loopback-only) |
| Local chat model | `qwen3:8b` (`5.2 GB`, thinking disabled via `reasoning: false`) |
| Local embedding model | `nomic-embed-text:latest` (`274 MB`) |

## Local Document Corpus

All 5 fixtures under `lab/corpus/` are plain-text (`.txt`) documents using fictional Northbridge Campus Network data:

1. `campus-topology.txt` — 18-building campus topology (4 core, 36 distribution, 142 access, 2 border routers) and RFC 5737 / RFC 3849 dual-stack addressing plan.
2. `ospf-assessment.txt` — OSPFv2/OSPFv3 vs. RFC 5838 trade-offs, `Area 0.0.0.0` / stub scaling, BFD bench failover (`280 ms` IPv4 / `310 ms` IPv6), and team readiness (`7/8` engineers).
3. `isis-assessment.txt` — Flat Level-2 MT-ISIS design, CLNS/NET addressing (`49.0001.1920.0002.xxxx.00`), Layer-2 isolation, TLV extensibility, `245 ms` bench failover, and training gap (`2/8` engineers, 40 hours).
4. `ops-and-sla-requirements.txt` — `99.99%` uptime, `<500 ms` failover with `50 ms x 3` BFD, hitless maintenance, 5-year growth (`18` to `40` buildings, `36` to `80` distribution routers), and Ansible/gNMI requirements.
5. `hardware-and-licensing.txt` — Fictional platform matrix (`NetCore X4800/X2400`, `DistroStack D3600/D2400`, `EdgeLeaf S2400`) showing `$0` incremental OSPF Base License cost vs. `$43,200` (`$1,800` × 24) for D3600 IS-IS Advanced licenses and 12 legacy D2400 units lacking IS-IS until Year-3 end-of-support.

## Install Steps & How to Run

For the exact step-by-step live operator commands in a fresh `~/gptr-lab` directory (with per-step duration estimates), see [lab/ONCAMERA.md](lab/ONCAMERA.md).

### Prerequisites (Ubuntu 24.04)

```bash
# Ensure venv and pip are available
sudo apt-get update && sudo apt-get install -y python3.12-venv python3-pip

# Verify local Ollama is reachable on loopback and pull the embedding model if needed
curl -fsS http://127.0.0.1:11434/api/tags >/dev/null
ollama list
ollama pull nomic-embed-text
```

### Automated End-to-End Run

From a lab directory containing the files from `lab/` (`requirements.txt`, `run_demo.sh`, `run_research.py`, `verify_citations.py`, and `corpus/`):

```bash
bash run_demo.sh
```

`lab/run_demo.sh` checks Ollama, creates `.venv`, installs the pinned `requirements.txt`, records `outputs/versions.txt`, runs `run_research.py` in strict local-only mode to produce `outputs/brief.md` and `outputs/timings.json`, and runs `verify_citations.py` to produce `outputs/citation_report.json`.

### Verification Suite

Run the 10-check automated verification suite against the completed lab directory:

```bash
bash tests/run_checks.sh <LAB_DIR>
```

## Observed Results

All raw sanitized outputs from the live vee em run are stored in `evidence/`.

### Timings (`evidence/timings.json`)

| Metric | Observed Value |
| :--- | :--- |
| Mode | `local_only` (`http://127.0.0.1:11434`) |
| LLM / Embedding models | `qwen3:8b` (`reasoning_disabled: true`) / `nomic-embed-text` |
| Web searches executed | `0` (`noop_retriever_intercepts: 1`) |
| `<think>` tags detected | `0` |
| Phase 1 — `conduct_research` | `61.535s` (Call #1 `_agenerate`: `45.31s`, `539` chars; Call #2 `_agenerate`: `15.557s`, `169` chars) |
| Phase 2 — `write_report` | `300.368s` (Call #3 `_astream`: `300.301s`, `3,678` chars) |
| **Total wall-clock time** | **`361.926s`** (~6 minutes) |
| Model calls summary | `3` LLM calls (`361.168s`), `0` embedding calls (`0s`) |
| Generated brief size | `462` words (`3,678` chars) |

### Generated Brief (`evidence/brief.md`)

GPT Researcher selected the `Network Engineering Agent` persona, generated two local sub-queries, and wrote a 462-word Markdown decision brief recommending **OSPF** for the Northbridge Campus Network—citing Base License inclusion (`$0` incremental cost across 42 routers), campus growth from 18 to 40 buildings (36 to 80 distribution routers), `Area 0.0.0.0` with optional district stub areas, the `$43,200` (`$1,800`/switch) IS-IS Advanced license cost on 24 `DistroStack D3600` units, and the 12 legacy `DistroStack D2400` units lacking IS-IS support.

### Citation Verification (`evidence/citation_report.json` & `evidence/citation_report_negative.json`)

- **Positive run (`brief.md`)**: `PASS` (exit code `0`) — `12/12` citations matched, `0` unmatched, `5/5` corpus files cited (`campus-topology.txt`, `hardware-and-licensing.txt`, `isis-assessment.txt`, `ops-and-sla-requirements.txt`, `ospf-assessment.txt`).
- **Negative run (`tampered_brief.md`)**: Appending `- fake-bgp-study.txt` and `- https://example.com/ospf-guide` produced `FAIL` (exit code `1`) — `12` matched, `2` unmatched (`fake-bgp-study.txt` flagged as `not_found_in_corpus`; `https://example.com/ospf-guide` flagged as `external_url_in_local_mode`).

### Automated Checks (`evidence/checks.log`)

`tests/run_checks.sh` passed **10/10** assertions (`ALL CHECKS PASSED (10/10)`), validating pinned versions, virtualenv metadata, loopback-only Ollama binding (`127.0.0.1:11434`), model presence, timing telemetry (`0` web searches, `0` think tags), brief content, positive and negative citation verification, and corpus hygiene.

## Practical Limits Observed

- **CPU-only `qwen3:8b` latency**: On 8 vCPUs without a GPU, the 3 LLM calls took `361.168s` total, with `300.301s` spent streaming the 462-word report. Keeping `MAX_ITERATIONS=2`, `MAX_SUBTOPICS=2`, `TOTAL_WORDS=350`, and `CURATE_SOURCES=false` is essential for reasonable CPU runtimes.
- **Disabling `qwen3` thinking (`reasoning: false`)**: Passing `LLM_KWARGS={"reasoning": false}` to `langchain-ollama`'s `ChatOllama` suppresses `<think>` chains (`think_tags_detected: 0`), avoiding multi-minute hidden reasoning overhead on CPU.
- **`NoOpRetriever` required for true zero-web-search**: Even with `REPORT_SOURCE=local`, GPT Researcher's `plan_research()` still calls `researcher.retrievers[0].search()` once during planning. Assigning `researcher.retrievers = [NoOpRetriever]` intercepted that 1 planner call and guaranteed `0` outbound web requests without any search API key.
- **`.txt` vs. `.md` local loader overhead**: GPT Researcher's `DocumentLoader` loads `.txt` files via lightweight `TextLoader`, whereas `.md` files route through `UnstructuredMarkdownLoader` (which adds heavier parsing/`nltk` overhead). Storing the local corpus as `.txt` avoids unnecessary loader dependencies.
- **Citation existence vs. numerical verification**: `verify_citations.py` proves every cited source file exists locally and rejects hallucinated filenames or external URLs, but a small 8B local model can still misread a number inside a valid source (for example, `evidence/brief.md` accurately cited `hardware-and-licensing.txt` while summarizing the `$114,000` total hardware cost for 12 `DistroStack D2400` units as "$114,000 per unit" instead of `$9,500` per unit). Always review critical figures before acting on generated briefs.

## Repository Structure

- `lab/` — `requirements.txt`, `run_demo.sh`, `run_research.py`, `verify_citations.py`, `ONCAMERA.md`, and `corpus/` (5 fictional `.txt` docs).
- `tests/run_checks.sh` — 10-check verification script.
- `evidence/` — Sanitized raw outputs from the live vee em run (`versions.txt`, `ollama_models.txt`, `timings.json`, `brief.md`, `citation_report.json`, `citation_report_negative.json`, `demo_run.log`, `checks.log`).
- `prompts/PROMPTS.md` — Exact prompts and runtime configuration in execution order.
- `narration.txt` — Spoken walkthrough script grounded strictly in observed results.

---

## Live on-camera run (2026-12-06 remake)

Recorded live in a fresh lab vee em restored from a clean checkpoint, in `~/gptr-lab`. Differences from the runbook above: the venv is created with `uv` (the stock image has no `python3.12-venv`, and no system packages are installed), and the negative citation test writes `outputs/tampered_brief.md` instead of using a temp file. Raw outputs are in `evidence/on-camera/`.

| Step | Result |
| --- | --- |
| Research run (local `qwen3:8b`, reasoning off, no-op web retriever) | 394 s total (58 s research, 336 s report), 3 LLM calls, 0 web searches, 0 think tags, 513-word brief |
| `verify_citations.py` on the brief | PASS: 10/10 citations are real corpus files; `isis-assessment.txt` never cited |
| Negative test (fake file + external URL appended) | FAIL as expected, exit code 1 |

Hand fact-check of the live brief: the cost figures match `hardware-and-licensing.txt`, but the Base License fact is cited to `ospf-assessment.txt` (it is only in `hardware-and-licensing.txt`), the single backbone area is cited to `campus-topology.txt` (it is only in `ospf-assessment.txt`), the IS-IS assessment's advantages are left out, and "OSPF has more tooling" is not in any document. A citation check proves a file exists, not that it supports the claim. `evidence/on-camera/video_spec.py` is the exact narration and command script used for the recording.
