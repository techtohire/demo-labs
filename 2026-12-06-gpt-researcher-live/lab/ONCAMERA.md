# On-Camera Runbook — GPT Researcher (Local-Only + Ollama)

Target directory for the live recording inside the Ubuntu 24.04 desktop vee em: `~/gptr-lab`
Local LLM service: Ollama at `http://127.0.0.1:11434` (`qwen3:8b` + `nomic-embed-text`, CPU-only, no cloud API keys, no web search).

---

## Step 1 — Verify Local Ollama Service and Models (~15 seconds)

```bash
curl -fsS http://127.0.0.1:11434/api/tags | head -c 200; echo
ollama list
```

If `nomic-embed-text` is not yet listed, pull it (~15 seconds):

```bash
ollama pull nomic-embed-text
```

---

## Step 2 — Create Fresh Lab Directory and Python Virtual Environment (~15 seconds)

If `python3.12-venv` is not already installed on the vee em (~20 seconds):

```bash
sudo apt-get update && sudo apt-get install -y python3.12-venv python3-pip
```

Create the fresh working directory and activate a virtual environment:

```bash
mkdir -p ~/gptr-lab/corpus ~/gptr-lab/outputs
cd ~/gptr-lab
python3 -m venv .venv
source .venv/bin/activate
```

---

## Step 3 — Install Pinned Upstream GPT Researcher (~2 minutes)

Copy the lab scripts (`requirements.txt`, `run_research.py`, `verify_citations.py`, `run_demo.sh`) and the 5 corpus `.txt` files into `~/gptr-lab/` and `~/gptr-lab/corpus/`, then install from PyPI:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Verify exact installed versions (~2 seconds):

```bash
python -c "import importlib.metadata as m; print('\n'.join(f'{p}=={m.version(p)}' for p in ['gpt-researcher','langchain-ollama','ollama','langchain-community','langchain-core','python-dotenv']))"
```

Expected output:
- `gpt-researcher==0.17.0`
- `langchain-ollama==1.2.0`
- `ollama==0.6.5`
- `langchain-community==0.4.2`
- `langchain-core==1.9.2`
- `python-dotenv==1.2.4`

---

## Step 4 — Inspect the Local Document Corpus (~15 seconds)

Show that all 5 fictional Northbridge Campus Network documents are local plain-text files using RFC 5737 / RFC 3849 documentation addresses:

```bash
ls -lh corpus/
head -n 12 corpus/hardware-and-licensing.txt
```

---

## Step 5 — Run GPT Researcher in Local-Only Mode (~6 minutes on CPU-only `qwen3:8b`)

Run the research script (local corpus only, `NoOpRetriever` blocks any web search, `qwen3:8b` thinking disabled via `reasoning=False`, every LLM call timed):

```bash
python run_research.py \
  --corpus corpus \
  --out-brief outputs/brief.md \
  --out-timings outputs/timings.json
```

Observed reference timings on 8 vCPU (CPU-only):
- Research planning + sub-query pass (`conduct_research`): ~62 seconds (2 LLM calls: ~45s + ~16s)
- Report generation (`write_report`): ~300 seconds (1 streaming LLM call)
- Total wall-clock time: ~362 seconds (~6 minutes)
- Outbound web searches executed: `0` (1 planner search call intercepted by `NoOpRetriever`)
- `<think>` tags detected: `0`

---

## Step 6 — Inspect the Generated Cited Brief and Timing JSON (~30 seconds)

```bash
cat outputs/brief.md
cat outputs/timings.json
```

---

## Step 7 — Verify Every Citation Against the Local Corpus (~5 seconds)

Run the citation verifier on the generated brief:

```bash
python verify_citations.py \
  --brief outputs/brief.md \
  --corpus corpus \
  --json outputs/citation_report.json
```

Expected result: `PASS` (all citations map to real files in `corpus/`, 0 unmatched, 5/5 corpus sources cited, exit code `0`).

---

## Step 8 — Negative Demo: Catch Hallucinated and External Citations (~10 seconds)

Demonstrate that the verifier catches both a nonexistent local filename and an unexpected external URL:

```bash
cp outputs/brief.md /tmp/tampered_brief.md
printf "\n- fake-bgp-study.txt\n- https://example.com/ospf-guide\n" >> /tmp/tampered_brief.md
python verify_citations.py --brief /tmp/tampered_brief.md --corpus corpus
echo "Exit code: $?"
rm -f /tmp/tampered_brief.md
```

Expected result: `FAIL` with 2 unmatched citations (`not_found_in_corpus` and `external_url_in_local_mode`) and exit code `1`.

---

## One-Command Automated Equivalent

To run Steps 1–7 automatically from a fresh `~/gptr-lab` containing the scripts and `corpus/`:

```bash
bash run_demo.sh
```
