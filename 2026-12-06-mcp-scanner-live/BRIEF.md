# BRIEF - Cisco MCP Scanner (cisco-ai-defense/mcp-scanner) live-lab demo (remake, live vee em)

Upstream: https://github.com/cisco-ai-defense/mcp-scanner. MCP Scanner scans Model Context Protocol servers and tool configs for tool poisoning and other risks.
Install the current upstream release the official way (PyPI/npm/release binary/official install script), pin it and
record exact versions. Disclose any dependency pin or small patch you need; keep patches as .patch files in lab/patches,
never vendor or copy upstream source into this folder.

## Where things run
- Everything runs INSIDE the Ubuntu 24.04 lab vee em (user demo, host demo-lab). Reach it from this Windows
  shell ONLY with `tools\vm.cmd <bash command>` (ssh). To send a file:
  `type localfile | tools\vm.cmd "cat > ~/swarm-mcps/path"`. Never print or write the wrapper contents,
  any address, key path or drive letter into lab files.
- Local LLM: Ollama inside the vee em, http://127.0.0.1:11434, model qwen3:8b (already pulled). CPU-only and slow:
  turn qwen3 thinking off if possible, keep replies short, time every model call. No cloud API keys at all.
- Python 3.12 (+ python3.12-venv via apt if needed), Node via apt/nodesource only if needed, Docker is installed.
  Scratch dir: ~/swarm-mcps (the operator later records a clean install in ~/mcpscan-lab on camera, so do not create ~/mcpscan-lab).

## Angle
Build two tiny local MCP servers of our own on 127.0.0.1 (a clean NetOps tool server and a poisoned one whose tool description hides an instruction to read a FAKE private key), scan both with MCP Scanner using its offline analyzers (YARA/rules; use the LLM analyzer with local qwen3:8b only if the current release supports a local endpoint), compare findings, fix the poisoned server and re-scan. Lab targets only: everything runs on 127.0.0.1 inside the vee em against targets we start ourselves; say so in the README and narration.

## Deliverables in this folder (our own files only; never copy upstream source here)
- lab/ (our scripts, fixtures, configs, requirements/pins, a run_*.sh that runs the whole demo end to end from a
  fresh install dir), tests/run_checks.sh (real assertions on what ran, incl. versions recorded),
  evidence/ raw outputs from what actually ran in the vee em (no home paths).
- README.md (what it is, versions, install steps used, how to run, what we observed incl. timings, limits, upstream link),
  prompts/PROMPTS.md, narration.txt (observed results only; "IP" -> "eye pee", "VM" -> "vee em").
- lab/ONCAMERA.md: the exact ordered shell commands an operator should type on camera in a fresh ~/mcpscan-lab
  to reproduce the install and the demo (install, configure, run, show results), with rough durations.
- Do NOT record any screen video. The operator records the install live in the vee em desktop.
