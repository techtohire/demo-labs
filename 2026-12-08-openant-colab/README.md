# OpenAnt Live Lab (2026-12-08-openant-colab)

Hands-on lab demonstrating [OpenAnt](https://github.com/knostic/OpenAnt) (by knostic), an open-source two-stage LLM static security analyzer, scanning a small deliberately vulnerable NetOps Flask application and its remediated version.

> **Lab-Only Notice:** All target applications in this lab bind strictly to `127.0.0.1:5050` inside an isolated Ubuntu 24.04 lab VM using synthetic RFC 5737 documentation IP ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`). Never run security tools against third-party or public systems.

## Upstream Project

- Repository: https://github.com/knostic/OpenAnt
- Pinned commit tested: `22c2003a1cc181a4a564ce55aba575f1a77afb85`
- Important: Do **not** install `openant` from PyPI — the PyPI package named `openant` is an unrelated ANT+ wireless fitness sensor library. Install `libs/openant-core` from the upstream GitHub repository.

## Architecture & Model Used

- **Lab VM:** Ubuntu 24.04 LTS desktop VM running Python 3.12, OpenAnt (`openant-core` 0.1.0), Flask 3.1.0, Werkzeug 3.1.3, and the local loopback target apps on `127.0.0.1:5050`.
- **LLM Backend:** `qwen2.5-coder:14b` (9.0 GB, 4-bit quantized) hosted in Ollama on a Google Colab Tesla T4 GPU (15 GB VRAM, 100% GPU), reached from the VM through a local loopback timing proxy on `127.0.0.1:11435` (`lab/colab_proxy.py`).

## Quick Start

```bash
# 1. Prerequisites
sudo apt-get update && sudo apt-get install -y python3-venv python3-pip

# 2. Clone OpenAnt at pinned commit and install into a venv
git clone https://github.com/knostic/OpenAnt.git src/OpenAnt
git -C src/OpenAnt checkout 22c2003a1cc181a4a564ce55aba575f1a77afb85
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install src/OpenAnt/libs/openant-core
pip install -r lab/requirements.txt

# 3. Install OpenAnt config pointing to 127.0.0.1:11435/v1
mkdir -p ~/.config/openant
cp lab/openant_colab_config.json ~/.config/openant/config.json

# 4. Start the local loopback proxy (reads optional COLAB_LLM_URL / COLAB_LLM_TOKEN from ~/.config/openant/.colab_env, or defaults to local Ollama on 127.0.0.1:11434)
OUT_DIR="$PWD/out" python lab/colab_proxy.py > out/proxy.log 2>&1 &

# 5. Run live curl smoke tests and OpenAnt --verify scans
openant scan lab/app_vuln -l python --verify --llm-config colab --workers 1 -o out/scan_vuln
openant scan lab/app_fixed -l python --verify --llm-config colab --workers 1 -o out/scan_fixed
python3 lab/live/summary.py out/scan_vuln
python3 lab/live/summary.py out/scan_fixed
```

## Observed Results (Live Run)

### 1. Vulnerable App (`lab/app_vuln/app.py`, 2.2 min total)

| Code Unit | Stage 1 Detect | Stage 2 Verify | Manual `curl` Ground Truth |
|---|---|---|---|
| `app.py:api_ping` | `vulnerable` (CWE-78) | `incomplete:vulnerable` | **True Positive** — `; echo lab-marker-ok` executed via `shell=True` |
| `app.py:api_device` | `vulnerable` (CWE-89) | `incomplete:vulnerable` | **True Positive** — `' OR '1'='1` dumped all 4 rows |
| `app.py:api_status` | `vulnerable` (CWE-89) | `incomplete:vulnerable` | **False Positive** — decoy rejected SQLi with HTTP 400 |
| `app.py:init_db`, `get_db`, `__module__` | `safe` | `(not verified)` | Safe |

### 2. Fixed App (`lab/app_fixed/app.py`, 2.2 min total)

| Code Unit | Stage 1 Detect | Stage 2 Verify | Manual `curl` Ground Truth |
|---|---|---|---|
| `app.py:api_device` | `safe` | `(not verified)` | **Fixed** — parameterized `?` + `SAFE_HOSTNAME_RE` returned HTTP 400 on SQLi |
| `app.py:api_status` | `safe` | `(not verified)` | **Safe** — returned HTTP 400 on SQLi |
| `app.py:api_ping` | `vulnerable` (CWE-78) | `incomplete:vulnerable` | **False Positive** — `SAFE_HOSTNAME_RE.fullmatch(host)` + `subprocess.run([...], shell=False)` rejected `; id` and `-c` with HTTP 400 |
| `app.py:init_db`, `get_db`, `__module__` | `safe` | `(not verified)` | Safe |

### 3. Model Timing & Limits

- Total LLM calls across both `--verify` scans: **39 calls** logged in `evidence/model_timings.jsonl`.
- OpenAnt's own `SUMMARY_REPORT.md` notes: *"Stage 2 ran on the same model as Stage 1 and is not an independent instrument."* Configure a separate, stronger model for `verify` if you want independent Stage 2 adjudication, and always confirm static findings with manual or dynamic tests before gating CI/CD.

## Files Included

- `lab/app_vuln/app.py` — deliberately vulnerable NetOps Flask app (loopback only)
- `lab/app_fixed/app.py` — remediated Flask app (allowlist regex, parameterized SQLite, `shell=False`)
- `lab/testdata/devices.json` — synthetic RFC 5737 device inventory
- `lab/openant_colab_config.json` — OpenAnt LLM profile targeting `127.0.0.1:11435/v1`
- `lab/colab_proxy.py` — local loopback proxy with JSONL latency/token logging
- `lab/requirements.txt` — pinned Flask & Werkzeug versions
- `lab/live/` — live smoke and summary helper scripts
- `evidence/` — raw `SUMMARY_REPORT.md`, disclosure reports, and `model_timings.jsonl` from the observed run
