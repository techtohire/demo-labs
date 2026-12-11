# Detection-as-Code Foundry (`DOC-foundry`) Hands-On: Proving a Sigma Rule (Offline Lab)

Hands-on offline detection-engineering lab running [DOC-foundry](https://github.com/mjha-arya/DOC-foundry) (pinned upstream commit `35c79340005484daf7511f12aa6ff29a65364d72`) in WSL Ubuntu with zero cloud API keys — demonstrating how an adversarial Blue-vs-Red loop plus a deterministic Sigma referee authors, attacks, repairs, proves, and cryptographically gates a `Certutil` LOLBin (`T1105`) Sigma rule.

> **Upstream repository (linked only, not copied):** https://github.com/mjha-arya/DOC-foundry (`35c79340005484daf7511f12aa6ff29a65364d72`)

## What This Lab Proves

1. **Scenario 1 — Blue-vs-Red Self-Repair Proof & Refused Agent Self-Deploy (`3.94s`, `rc=0`):**
   - **Round 1 (`certutil-urlcache-download`):** `FP=0`, `FN=0`, yet `2/10` mechanical mutations evaded and `1/1` Red-Team LOLBAS rename attack bypassed the rule -> referee verdict: **`brittle -> repair`**.
   - **Round 2 (`certutil-download-origfilename` — rename-resistant):** Blue re-authors using `OriginalFileName` (`SigmaHQ T1036.003` + `T1105`), achieving `TP=2, FN=0, FP=0, TN=4` (`precision=1.0, recall=1.0`), `0/10` mutation evasions, and `0/1` Red-Team evasions -> referee verdict: **`real-coverage -> converged`**.
   - **Kartikeya's Gate:** `blast_radius=0.1793 * capability_delta=0.7 = 0.1255 -> HUMAN_REQUIRED`.
   - **Deploy Without Approval:** Refused cleanly (`The authoring agent cannot mint this token`) bound to reproducibility hash `sha256:93c48d7414957c59d498a1a3e72bddeb52b543554c745f4006a370d7a3ceeee1`.
2. **Scenario 2 — Human-in-the-Loop Approval (`--approve alice`, `3.77s`, `rc=0`):**
   - Re-running with `--approve alice` computes the **exact same reproducibility hash** (`sha256:93c48d7414957c59d498a1a3e72bddeb52b543554c745f4006a370d7a3ceeee1`), mints a hash-bound approval token for `alice`, and authorizes deployment through `HUMAN_REQUIRED`.
3. **Scenario 3 — Deterministic Engine & Workflow Verification (`--evals`, `4.11s`, `rc=0`):**
   - `python src/run.py --evals` executes **40 tests in 0.837s — OK** (covering loop termination, Red-Team verification, unevaluable-rule repair, and gate enforcement).

## Quickstart (WSL Ubuntu, 100% Offline)

```bash
git clone --depth 1 https://github.com/mjha-arya/DOC-foundry.git /tmp/docfoundry-src
python3 -m venv ~/remake-docfoundry-venv
~/remake-docfoundry-venv/bin/pip install -r /tmp/docfoundry-src/requirements.txt
~/remake-docfoundry-venv/bin/python lab/run_scenarios.py
```

## Lab Layout

- `lab/run_scenarios.py` — Runs all 3 offline DOC-foundry scenarios and captures `evidence/01-doc-foundry-scenarios.json`.
- `evidence/01-doc-foundry-scenarios.json` — Raw verified convergence tables, Kartikeya's Gate outputs, SHA-256 hash proofs, and 40/40 `--evals` results.
