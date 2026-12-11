# ApexHunter Live-Lab Install Notes

Reproducible installation and verification steps inside the Ubuntu 24.04 lab vee em (`demo@demo-lab`, Python 3.12.3, local Ollama with `qwen3:8b`).

## 1. Upstream Repository & Pinned Commit

- **Repository:** `https://github.com/bogdanticu88/ApexHunter`
- **Branch:** `master`
- **Verified Commit:** `340325973895c3ce04c3f9ffda29c48fc5021693` (`Update README: Add PyPI installation method`)

## 2. Verify Local Ollama Service

Confirm Ollama is running on `http://127.0.0.1:11434` and `qwen3:8b` is available:

```bash
curl -s http://127.0.0.1:11434/api/tags
```

The `ollama` Python SDK connects to `http://127.0.0.1:11434` by default (overrideable via `OLLAMA_HOST`).

## 3. System Prerequisite (`python3.12-venv`)

On a fresh Ubuntu 24.04 base checkpoint, `ensurepip` is not installed by default. Install `python3.12-venv`:

```bash
sudo apt-get update
sudo apt-get install -y python3.12-venv
```

## 4. Clone Upstream & Create Virtual Environment

```bash
mkdir -p ~/swarm-apexhunter
cd ~/swarm-apexhunter
git clone --branch master https://github.com/bogdanticu88/ApexHunter.git
cd ApexHunter
git checkout 340325973895c3ce04c3f9ffda29c48fc5021693

python3 -m venv ~/swarm-apexhunter/venv
source ~/swarm-apexhunter/venv/bin/activate
pip install --upgrade pip
```

## 5. Install Dependencies & Editable Package

Install `requirements.txt` first (upstream `pyproject.toml` omits `python-evtx`, `sqlparse`, and `pytest` which are listed in `requirements.txt`), then install ApexHunter in editable mode:

```bash
cd ~/swarm-apexhunter/ApexHunter
pip install -r requirements.txt
pip install -e .
```

Verify the CLI entrypoint and unit tests:

```bash
apexhunter --help
apexhunter run --help
pytest -v
```

## 6. Apply Upstream Bugfix Patches

Two real upstream bugs exist at commit `340325973895c3ce04c3f9ffda29c48fc5021693`:

1. **`lab/patches/01-fix-loader-return-conn.patch`** (`apexhunter/loader.py`):
   - **Bug:** `DataLoader.load_all()` omits `return self.conn` (returns `None` whenever `data_dir` exists) because `SET enable_external_access=false;` and `return self.conn` were mistakenly indented inside `_load_evtx()`. As a result, `AutonomousEngine.__init__` sets `self.conn = None` and every SQL step fails. Additionally, disabling `enable_external_access` inside `_load_evtx()` breaks loading any subsequent CSV/JSON/Parquet files in the same directory.
   - **Fix:** Move `SET enable_external_access=false;` and `return self.conn` from `_load_evtx()` to the end of `load_all()`.

2. **`lab/patches/02-fix-reporter-json-timestamp.patch`** (`apexhunter/reporter.py`):
   - **Bug:** `Reporter.export_json()` calls `json.dump(...)` with no `default` serializer. DuckDB `read_csv_auto` / `read_json_auto` parses ISO-8601 timestamps into `TIMESTAMP` columns which `fetchdf().to_dict('records')` converts to `pandas.Timestamp`, crashing `--export` with `TypeError: Object of type Timestamp is not JSON serializable`.
   - **Fix:** Add `default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o)` to `json.dump(...)`.

Copy the patch files into the vee em (e.g. `~/swarm-apexhunter/patches/`) and apply them cleanly:

```bash
cd ~/swarm-apexhunter/ApexHunter
git apply --check ~/swarm-apexhunter/patches/01-fix-loader-return-conn.patch
git apply --check ~/swarm-apexhunter/patches/02-fix-reporter-json-timestamp.patch
git apply ~/swarm-apexhunter/patches/01-fix-loader-return-conn.patch
git apply ~/swarm-apexhunter/patches/02-fix-reporter-json-timestamp.patch
```

## 7. CLI & Runtime Notes

- **Standard CLI:**
  ```bash
  source ~/swarm-apexhunter/venv/bin/activate
  apexhunter run \
    --playbook <path/to/playbook.yaml> \
    --data-dir <path/to/logs> \
    --model qwen3:8b \
    --export <path/to/report.json> \
    --markdown <path/to/report.md>
  ```
- **Model Precedence:** `AutonomousEngine` reads `playbook['global']['llm_model']` first and only falls back to `--model` if `global.llm_model` is omitted. Set `global.llm_model: qwen3:8b` (or omit `global.llm_model` and pass `--model qwen3:8b`).
- **Threat Intel Directory:** `TIEnricher` reads `playbook['global']['ti_dir']` (defaults to `intel` relative to the current working directory).
- **Markdown Viewer Hook:** `cli.py` calls `open_file_default(markdown)` (`xdg-open` on Linux) after writing `--markdown`; in headless SSH sessions it emits a harmless `Gtk-WARNING` and exits `0`, while in the desktop GUI session it opens the generated Markdown file.
- **CPU Inference Latency (`qwen3:8b`):** Inside the vee em, Ollama runs `qwen3:8b` on CPU (`100% CPU`). Because `qwen3:8b` has thinking enabled by default in Ollama, `ollama.chat()` calls without `think=False` can take 1–2+ minutes per LLM call. Keep LLM-analyzed steps focused and compact.
