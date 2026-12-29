# PyCQA Bandit 1.9.4 — Forced AI-Generated Code SAST Admission Gate in GNS3

- **Featured Open-Source Project:** [PyCQA/bandit](https://github.com/PyCQA/bandit) (`v1.9.4`, **8,448★**)
- **Category:** AI Defensive Security
- **Why It Matters:** AI coding assistants frequently hallucinate dangerous Python patterns (`subprocess(..., shell=True)`, `eval()`, `yaml.load()`, `pickle.loads()`). Forcing every AI-generated automation script through a network-enforced **Bandit AST Admission Gate** blocks MEDIUM/HIGH vulnerabilities (`B602`, `B307`, `B506`) before code ever touches production NetOps runners.

## Topology Diagram
![Bandit AI-Code SAST Gate Topology](gns3/topology.png)

## Replication Paths
- **Option A (Portable Archive):** Import `gns3/bandit-ai-code-sast-admission-gate.gns3project` in GNS3.
- **Option B (Automated API Build):**
  ```bash
  export GNS3_SERVER="http://127.0.0.1:3080"
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```
