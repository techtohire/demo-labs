# On-Camera Runbook — Stagehand NetOps Firewall Audit

Exact ordered shell commands to type live inside the Ubuntu 24.04 lab vee em in a fresh `~/stagehand-lab` directory.

- **Light theme:** Use a light terminal theme and light Firefox theme; the synthetic firewall web GUI renders in light theme by default.
- **Lab target only:** Everything runs against our own synthetic firewall admin web GUI bound strictly to `127.0.0.1:18080` and local Ollama on `127.0.0.1:11434`. Never target third-party or public systems.
- **Total rough duration:** ~8 minutes end to end (including ~4.9 minutes of CPU-only Ollama `qwen3:8b` inference).

---

## Step 1: Create Fresh Lab Directory & Check Prerequisites (~30 seconds)

Copy the `lab/` and `tests/` folders from the staged lab bundle into a clean `~/stagehand-lab` directory, then verify Python and local Ollama:

```bash
mkdir -p ~/stagehand-lab
cd ~/stagehand-lab
cp -r ~/swarm-stagehand/lab ~/swarm-stagehand/tests .
ls -la
python3 --version
ollama --version
curl -fsS http://127.0.0.1:11434/api/tags | grep -o '"qwen3:8b"'
```

Expected: `Python 3.12.3`, `ollama version is 0.40.21`, and `"qwen3:8b"` present on `127.0.0.1:11434`.

---

## Step 2: Install `python3.12-venv` and Official Google Chrome `.deb` (~60 seconds)

Avoid `apt install chromium-browser` on Ubuntu 24.04 (it installs Snap Chromium, whose AppArmor confinement blocks Stagehand's extension loading). Install `python3.12-venv` and the official Google Chrome `.deb` package instead:

```bash
sudo apt-get update
sudo apt-get install -y python3.12-venv
curl -fsSL -o /tmp/google-chrome-stable_current_amd64.deb \
  https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo apt-get install -y /tmp/google-chrome-stable_current_amd64.deb
rm -f /tmp/google-chrome-stable_current_amd64.deb
google-chrome-stable --version
```

Expected: `Google Chrome 158.0.8127.107` (or current stable `.deb`).

---

## Step 3: Create Virtual Environment & Install Pinned Stagehand (~30 seconds)

Install the official upstream PyPI release (`stagehand==4.5.0`) with pinned dependencies from `lab/requirements.txt`:

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r lab/requirements.txt
.venv/bin/python -c "import stagehand, pydantic; print('stagehand', stagehand.__version__, 'pydantic', pydantic.__version__)"
```

Expected: `stagehand 4.5.0 pydantic 2.14.4`.

---

## Step 4: Start the Synthetic Firewall GUI & Show It in Firefox (~60 seconds)

Start the synthetic firewall GUI on `127.0.0.1:18080`, confirm it binds only to loopback, and open it in Firefox (light theme) so viewers see the login form, NAT Rules table, and Firewall Rules table:

```bash
.venv/bin/python lab/fw_gui_server.py --port 18080 --fixtures-dir lab/fixtures &
FW_PID=$!
sleep 1
ss -tlnp | grep 18080
firefox http://127.0.0.1:18080/login &
```

In Firefox:
1. Show the light-theme login page (`127.0.0.1:18080/login`).
2. Sign in with the synthetic lab credentials (`netops` / `Lab-Only-Pass-2026!`).
3. Click through **NAT Rules** (5 rows: `NAT-101`..`NAT-105`) and **Firewall Rules** (6 rows: `FW-201`..`FW-206`).

Then close Firefox (or leave it closed) and stop the preview server so `lab/run_demo.sh` can manage the server cleanly:

```bash
kill "${FW_PID}" && wait "${FW_PID}" 2>/dev/null || true
```

---

## Step 5: Run the End-to-End Stagehand + Ollama Audit (~5 minutes / ~293 seconds)

Run the full automated demo script from `~/stagehand-lab`:

```bash
bash lab/run_demo.sh
```

What happens live in the terminal (observed timings on CPU-only `qwen3:8b`, `think=false`):
- Starts the synthetic firewall GUI on `http://127.0.0.1:18080` and verifies `/health`.
- **Step 1/3 (`observe_login`):** ~`19.28s` — discovers the 3 login XPaths without sending the password to Ollama (`password_leaked=False`), then deterministically fills the form and lands on `/nat`.
- **Step 2/3 (`extract_nat`):** ~`122.24s` + `2.92s` verify — extracts all 5 NAT rules to `out/nat_rules.csv`.
- **Step 3/3 (`extract_firewall`):** ~`143.81s` + `2.95s` verify — navigates to `/firewall` and extracts all 6 firewall rules to `out/firewall_rules.csv`.
- Runs `diff -u` against `lab/fixtures/expected_nat.csv` and `lab/fixtures/expected_firewall.csv` and prints `PASS: Exact 100% CSV match for NAT and Firewall rule tables.`

---

## Step 6: Inspect Extracted CSVs, Privacy Audit Log & Checks (~45 seconds)

Show the extracted CSV tables, the per-call Ollama privacy audit log, the summary JSON, and exact diffs:

```bash
cat out/nat_rules.csv
cat out/firewall_rules.csv
cat out/ollama_audit.jsonl
cat out/versions.txt
diff -u lab/fixtures/expected_nat.csv out/nat_rules.csv && echo "NAT CSV: EXACT MATCH"
diff -u lab/fixtures/expected_firewall.csv out/firewall_rules.csv && echo "FIREWALL CSV: EXACT MATCH"
python3 -m json.tool out/run_summary.json | head -n 35
```

Note on `tests/run_checks.sh`: `tests/run_checks.sh` includes a guard check verifying that `~/stagehand-lab` does not exist prior to the live install (so it reports `14 passed, 0 failed` when run from the staging workspace). Inside `~/stagehand-lab`, the `diff -u` commands and `out/run_summary.json` (`"passed": true`, `"password_sent_to_llm": false`) confirm every assertion.
