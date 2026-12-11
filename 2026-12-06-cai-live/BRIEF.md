# BRIEF - CAI Cybersecurity AI (aliasrobotics/cai) live-lab demo (remake, live vee em)

Upstream: https://github.com/aliasrobotics/cai. CAI is an open-source framework of security agents and tools from Alias Robotics (final release on PyPI).
Install the current upstream release the official way (PyPI/npm/release binary/official install script), pin it and
record exact versions. Disclose any dependency pin or small patch you need; keep patches as .patch files in lab/patches,
never vendor or copy upstream source into this folder.

## Where things run
- Everything runs INSIDE the Ubuntu 24.04 lab vee em (user demo, host demo-lab). Reach it from this Windows
  shell ONLY with `tools\vm.cmd <bash command>` (ssh). To send a file:
  `type localfile | tools\vm.cmd "cat > ~/swarm-cai/path"`. Never print or write the wrapper contents,
  any address, key path or drive letter into lab files.
- Local LLM: Ollama inside the vee em, http://127.0.0.1:11434, model qwen3:8b (already pulled). CPU-only and slow:
  turn qwen3 thinking off if possible, keep replies short, time every model call. No cloud API keys at all.
- Python 3.12 (+ python3.12-venv via apt if needed), Node via apt/nodesource only if needed, Docker is installed.
  Scratch dir: ~/swarm-cai (the operator later records a clean install in ~/cai-lab on camera, so do not create ~/cai-lab).

## Angle
CAI red-team and blue-team agents on local Ollama qwen3:8b against a small deliberately vulnerable web app we run on 127.0.0.1 in Docker: red finds and proves one issue, blue reviews logs/config and proposes a fix, we apply it and show red no longer succeeds. Honest about 8B limits. Lab targets only: everything runs on 127.0.0.1 inside the vee em against targets we start ourselves; say so in the README and narration.

## Deliverables in this folder (our own files only; never copy upstream source here)
- lab/ (our scripts, fixtures, configs, requirements/pins, a run_*.sh that runs the whole demo end to end from a
  fresh install dir), tests/run_checks.sh (real assertions on what ran, incl. versions recorded),
  evidence/ raw outputs from what actually ran in the vee em (no home paths).
- README.md (what it is, versions, install steps used, how to run, what we observed incl. timings, limits, upstream link),
  prompts/PROMPTS.md, narration.txt (observed results only; "IP" -> "eye pee", "VM" -> "vee em").
- lab/ONCAMERA.md: the exact ordered shell commands an operator should type on camera in a fresh ~/cai-lab
  to reproduce the install and the demo (install, configure, run, show results), with rough durations.
- Do NOT record any screen video. The operator records the install live in the vee em desktop.
