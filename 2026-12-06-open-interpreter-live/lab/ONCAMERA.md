# On-Camera Runbook (`~/oi-lab`)

Exact ordered shell commands to type live on camera inside the Ubuntu 24.04 lab vee em (`demo@demo-lab`) in a fresh `~/oi-lab` directory.

- **Scope reminder (state on screen):** All commands target only our fictional RFC 5737 test files inside the isolated `oi-sandbox` directory in this live-lab vee em — never any third-party or public system.
- **Estimated total wall-clock time:** ~7–10 minutes (CPU-only `qwen3:8b` accounts for ~4–5 minutes of inference).

---

## Step 1 — Create fresh working directory & verify prerequisites (~15s)

```bash
mkdir -p ~/oi-lab/fixtures ~/oi-lab/sandbox ~/oi-lab/evidence
cd ~/oi-lab
python3 --version
ollama --version
ollama list
```

If `python3.12-venv` is not yet installed on a fresh `demo-base` checkpoint (~20s):

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq python3.12-venv
```

---

## Step 2 — Create Python 3.12 venv & install Open Interpreter (~60–90s)

Note the Python 3.12 fix: `open-interpreter==0.4.3` imports `pkg_resources`, which was removed in `setuptools>=82`. Pin `setuptools==80.10.2` (`<81`) so it imports cleanly with zero upstream source edits.

```bash
python3 -m venv ~/oi-lab/.venv
~/oi-lab/.venv/bin/python -m pip install -q --upgrade pip wheel
~/oi-lab/.venv/bin/pip install -q open-interpreter==0.4.3 setuptools==80.10.2
```

*(Optional fast deterministic install if `requirements.lock` is copied into `~/oi-lab`:)*

```bash
~/oi-lab/.venv/bin/pip install -q -r ~/oi-lab/requirements.lock
```

Verify the install (~3s):

```bash
~/oi-lab/.venv/bin/interpreter --version
~/oi-lab/.venv/bin/python -c "import importlib.metadata as m; print('open-interpreter:', m.version('open-interpreter'), 'setuptools:', m.version('setuptools'), 'litellm:', m.version('litellm'))"
```

---

## Step 3 — Create unprivileged sandbox user & verify boundaries (~15s)

Create a dedicated system user `oi-sandbox` with no sudo privileges and no access to list your home directory. Grant traverse-only (`--x`) ACL on `$HOME` so it can execute the read-only venv while only having write permission inside `~/oi-lab/sandbox`.

```bash
id -u oi-sandbox >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /bin/bash oi-sandbox
setfacl -m u:oi-sandbox:--x "$HOME"
chmod 0755 ~/oi-lab
sudo chown oi-sandbox:demo ~/oi-lab/sandbox
sudo chmod 2770 ~/oi-lab/sandbox
```

Verify the sandbox boundaries live on screen (~5s):

```bash
sudo -u oi-sandbox id
sudo -u oi-sandbox ls "$HOME"          # expect: Permission denied
sudo -u oi-sandbox touch /etc/resolv.conf   # expect: Permission denied
sudo -u oi-sandbox sudo -n true        # expect: password required
```

---

## Step 4 — Stage the fictional NetOps fixtures in the sandbox (~10s)

Copy `resolv.lab.conf`, `routes.json`, and `subnets.json` into `~/oi-lab/fixtures/` and `~/oi-lab/sandbox/` (and `run_tasks.py` into `~/oi-lab/`):

```bash
cp ~/oi-lab/fixtures/* ~/oi-lab/sandbox/
sudo chown oi-sandbox:demo ~/oi-lab/sandbox/resolv.lab.conf ~/oi-lab/sandbox/routes.json ~/oi-lab/sandbox/subnets.json
sudo chmod 0660 ~/oi-lab/sandbox/resolv.lab.conf ~/oi-lab/sandbox/routes.json ~/oi-lab/sandbox/subnets.json
cat ~/oi-lab/sandbox/resolv.lab.conf
```

---

## Step 5 — Run Open Interpreter on local Ollama `qwen3:8b` inside the sandbox (~3–5 min)

Key local-LLM settings in `run_tasks.py`:
- `model = "ollama_chat/qwen3:8b"` against `http://127.0.0.1:11434` (loopback only, no cloud keys).
- `think = False` passed to Ollama `/api/chat` (plus `/no_think` in system message) to disable slow chain-of-thought reasoning on CPU.
- `auto_run = True` is guarded in code: `run_tasks.py` refuses to run unless UID != 0, user == `oi-sandbox`, and `cwd` is inside `~/oi-lab/sandbox`.

```bash
LAB="$HOME/oi-lab"
sudo -u oi-sandbox \
  env HOME="$LAB/sandbox" \
      XDG_CONFIG_HOME="$LAB/sandbox/.config" \
      XDG_CACHE_HOME="$LAB/sandbox/.cache" \
      OI_SANDBOX_USER=oi-sandbox \
      OI_SANDBOX_DIR="$LAB/sandbox" \
      OI_RESULTS_DIR="$LAB/sandbox/results" \
  bash -c "cd '$LAB/sandbox' && '$LAB/.venv/bin/python' '$LAB/run_tasks.py'" \
  2>&1 | tee "$LAB/evidence/run_tasks.log"
```

---

## Step 6 — Inspect what Open Interpreter ran, what it got right, and any mistakes (~30s)

```bash
diff -u ~/oi-lab/fixtures/resolv.lab.conf ~/oi-lab/sandbox/resolv.lab.conf || true
cat ~/oi-lab/sandbox/resolv.lab.conf
cat ~/oi-lab/sandbox/routes_summary.txt 2>/dev/null || echo "(routes_summary.txt not created)"
cat ~/oi-lab/sandbox/duplicate_subnets.txt 2>/dev/null || echo "(duplicate_subnets.txt not created)"
```

Show the per-call timings from the JSON report:

```bash
python3 -c "import json; r=json.load(open('sandbox/results/run_report.json')); print('Total wall:', r['total_wall_seconds'], 's'); [print(t['id'], 'wall:', t['wall_seconds'], 's calls:', [c['wall_seconds'] for c in t['llm_calls']]) for t in r['tasks']]"
```
