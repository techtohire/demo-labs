# On-Camera Runbook — Aider + Local Ollama (`qwen3:8b`)

Run every command below inside the Ubuntu 24.04 desktop vee em in a fresh `~/aider-lab` directory.
Use a light terminal theme. All model calls target local Ollama on `http://127.0.0.1:11434` with no cloud API keys.

**Observed timing note (8-core CPU-only vee em):**
`qwen3:8b` generates at roughly **3.7–3.8 tokens/second** on CPU. Keep `think: false`, `--edit-format whole`, and `--map-tokens 0` so each Aider turn stays in the **2–8 minute** range instead of timing out.

---

## 1. Install Aider and pytest into a fresh venv (~1 min 15 sec)

Observed durations: `python3.12-venv` apt install + venv creation **~33s**; `pip install` of pinned packages **~38s**.

```bash
mkdir -p ~/aider-lab/repo/fixtures
cd ~/aider-lab

sudo apt-get update && sudo apt-get install -y python3.12-venv
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install aider-chat==0.86.2 pytest==9.2.0

python3 --version
git --version
ollama --version
aider --version
pytest --version
```

---

## 2. Configure Aider for local Ollama `qwen3:8b` (~15 sec)

Write `~/aider-lab/.aider.model.settings.yml` so Aider disables `qwen3` thinking tokens (`think: false`), uses `whole` edit format (more reliable than `diff` on 8B models), and caps context at `8192`:

```bash
cat > ~/aider-lab/.aider.model.settings.yml << 'EOF'
- name: ollama_chat/qwen3:8b
  edit_format: whole
  extra_params:
    think: false
    num_ctx: 8192
    temperature: 0.2
EOF

export OLLAMA_API_BASE=http://127.0.0.1:11434
```

---

## 3. Initialize an empty git repo and commit synthetic router fixtures (~20 sec)

Copy the four synthetic `.cfg` fixtures (`rtr-edge-01` drifted, `rtr-core-02` clean — RFC 5737 documentation eye pee addresses and RFC 6996 private ASNs only) into `~/aider-lab/repo/fixtures/`, then initialize git:

```bash
cd ~/aider-lab/repo
git init -b main
git config user.name "Demo User"
git config user.email "demo@example.invalid"

cat > .gitignore << 'EOF'
.aider*
__pycache__/
.pytest_cache/
*.pyc
EOF

git add .gitignore fixtures/
git commit -m "Initial commit: add synthetic router config fixtures"
git log --stat
```

---

## 4. Smoke-test local Ollama with `think: false` (~10–22 sec)

First call loads `qwen3:8b` into RAM (~21s); warm calls return in ~8s with 2 received tokens (confirming thinking is off).

```bash
aider \
  --model ollama_chat/qwen3:8b \
  --model-settings-file ~/aider-lab/.aider.model.settings.yml \
  --chat-mode ask \
  --yes-always \
  --no-auto-commits \
  --no-show-model-warnings \
  --no-check-update \
  --no-analytics \
  --message "Reply with OK only."
```

---

## 5. Build `drift_checker.py` with Aider (~3.5–7.5 min)

Observed duration: initial creation **~3.5 min** (`210s`, 51 lines); structured parser refinement **~7.5 min** (`453s`).

```bash
aider \
  --model ollama_chat/qwen3:8b \
  --model-settings-file ~/aider-lab/.aider.model.settings.yml \
  --edit-format whole \
  --map-tokens 0 \
  --yes-always \
  --auto-commits \
  --no-show-model-warnings \
  --no-check-update \
  --no-analytics \
  --read fixtures/rtr-edge-01.intended.cfg \
  --read fixtures/rtr-edge-01.running.cfg \
  --message "Create a concise Python 3 script drift_checker.py (stdlib only, under 120 lines). Parse Cisco IOS-style intended and running router configs (ignore ! comment lines and blank lines). Do not use flat line symmetric_difference. Parse structured sections: (1) ntp servers (report missing vs extra), (2) logging hosts (report missing vs extra), (3) interface blocks (initialize interface_name = None before the loop, reset on router/ip route/end, track each interface's ip address and shutdown/no shutdown state, and report the interface name when ip or admin state differs), and (4) static ip route entries (report missing vs extra). Expose compare_configs(intended_text, running_text) returning a sorted list of drift strings, and a CLI 'python3 drift_checker.py <intended.cfg> <running.cfg>' that prints each drift item or 'No drift detected.'."
```

Test the generated script immediately on both routers:

```bash
python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg
python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg
git log --stat -n 2
```

> **Honest 8B caveat to show on camera:** If `qwen3:8b` makes a small mistake (for example, forgetting `interface_name = None` before the loop or using a flat line diff), run a short targeted Aider follow-up prompt naming the exact error and show the resulting fix commit in `git log --stat`.

---

## 6. Build and run the `pytest` suite (~2.5–4.5 min)

Observed duration: test creation **~4.5 min** (`271s`); small follow-up fixes **~2–2.5 min** (`127–155s`).

```bash
aider \
  --model ollama_chat/qwen3:8b \
  --model-settings-file ~/aider-lab/.aider.model.settings.yml \
  --edit-format whole \
  --map-tokens 0 \
  --yes-always \
  --auto-commits \
  --no-show-model-warnings \
  --no-check-update \
  --no-analytics \
  --read drift_checker.py \
  --message "Create a concise pytest file test_drift_checker.py (under 45 lines) that imports compare_configs from drift_checker and pathlib.Path. Add 2 tests: (1) test_edge01_drift reads fixtures/rtr-edge-01.intended.cfg and fixtures/rtr-edge-01.running.cfg with Path(...).read_text(), asserts len(drift) == 7, and checks substring membership in '\n'.join(drift) for 192.0.2.11, 192.0.2.99, 192.0.2.20, GigabitEthernet0/0, GigabitEthernet0/1, 203.0.113.128, and 192.0.2.128; (2) test_core02_clean reads fixtures/rtr-core-02.intended.cfg and fixtures/rtr-core-02.running.cfg with Path(...).read_text() and asserts drift == []."

pytest -v
git log --stat -n 3
```

---

## 7. Request one concrete feature change (`--json` + exit codes) and inspect the diff (~8 min)

Observed duration: `--json` + exit code edit **~8 min** (`488s`).

```bash
aider \
  --model ollama_chat/qwen3:8b \
  --model-settings-file ~/aider-lab/.aider.model.settings.yml \
  --edit-format whole \
  --map-tokens 0 \
  --yes-always \
  --auto-commits \
  --no-show-model-warnings \
  --no-check-update \
  --no-analytics \
  drift_checker.py \
  --message "Update main() in drift_checker.py to use argparse with positional arguments intended and running plus an optional --json flag. When --json is passed, print json.dumps({'drifted': bool(drift), 'count': len(drift), 'items': drift}, indent=2). Always exit with sys.exit(1 if drift else 0). Keep compare_configs() and all parser functions unchanged."

git diff HEAD~1
python3 drift_checker.py --json fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo "exit=$?"
python3 drift_checker.py --json fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg; echo "exit=$?"
```

---

## 8. Add `--json` test coverage and run final `pytest -v` (~3–5 min, longer if linter auto-fixes)

Observed duration: **~15.5 min** when Aider's built-in linter caught a missing `import json` and ran an automatic second pass to fix and commit it; ~3–5 min without a lint retry.

```bash
aider \
  --model ollama_chat/qwen3:8b \
  --model-settings-file ~/aider-lab/.aider.model.settings.yml \
  --edit-format whole \
  --map-tokens 0 \
  --yes-always \
  --auto-commits \
  --no-show-model-warnings \
  --no-check-update \
  --no-analytics \
  test_drift_checker.py \
  --message "Import json, subprocess, and sys in test_drift_checker.py and add test_cli_json_and_exit_codes using subprocess.run([sys.executable, 'drift_checker.py', '--json', ...], capture_output=True, text=True). Assert fixtures/rtr-edge-01 returns exit code 1 with JSON drifted == True and count == 7, and fixtures/rtr-core-02 returns exit code 0 with JSON drifted == False and count == 0."

pytest -v
git log --stat
```
