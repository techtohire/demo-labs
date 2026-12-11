# Patches & Python 3.12 Install Fixes

No upstream Open Interpreter source files are vendored or modified in this repository.

## Observed Python 3.12 Install / Runtime Issues (open-interpreter==0.4.3)

1. **`python3.12-venv` missing on Ubuntu 24.04 base image**
   - Symptom: `python3 -m venv .venv` fails until `python3.12-venv` is installed via `apt-get install -y python3.12-venv`.
2. **`ModuleNotFoundError: No module named 'pkg_resources'` with `setuptools>=82`**
   - Symptom: Upgrading `setuptools` to `84.2.1` breaks `open-interpreter==0.4.3` at import time (`interpreter/core/utils/system_debug_info.py` line 4: `import pkg_resources`), because `setuptools>=82` removed `pkg_resources`.
   - Fix: Pin `setuptools==80.10.2` (`setuptools<81`) in `lab/requirements.txt` and `lab/requirements.lock`. No source patch required.
3. **Pip resolver backtracking on `google-api-core[grpc]`**
   - Symptom: Unconstrained `pip install open-interpreter==0.4.3` triggers extended pip backtracking across `google-api-core` versions.
   - Fix: Install from the exact `lab/requirements.lock` freeze snapshot for fast, deterministic builds.
4. **Ollama `qwen3:8b` thinking mode latency**
   - Symptom: Using `ollama/qwen3:8b` hits Ollama's legacy `/api/generate` endpoint and allows full chain-of-thought reasoning on CPU, causing single turns to exceed 2 minutes.
   - Fix: Use `ollama_chat/qwen3:8b` (Ollama `/api/chat`) and pass `think=False` in `lab/run_tasks.py` (plus `/no_think` in `system_message`).
