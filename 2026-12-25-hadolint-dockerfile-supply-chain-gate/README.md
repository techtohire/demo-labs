# Hadolint v2.17.0 — Forced Dockerfile Supply-Chain Security Admission Gate in GNS3

- **Featured Open-Source Project:** [hadolint/hadolint](https://github.com/hadolint/hadolint) (`v2.17.0`, **12,606★**)
- **Category:** Open-Source Security Tools
- **Why It Matters:** Unpinned `:latest` base images, embedded `sudo` invocations, and unpinned `apt-get` + piped shells introduce silent supply-chain drift and privilege escalation. Forcing container build specs through an inline **Hadolint v2.17.0 Admission Gate** blocks `DL3007`, `DL3004`, `DL3008`, and `DL4006` before builds ever reach production registries.

## Topology Diagram
![Hadolint Supply-Chain Gate Topology](gns3/topology.png)

## Replication Paths
- **Option A (Portable Archive):** Import `gns3/hadolint-dockerfile-supply-chain-gate.gns3project` in GNS3.
- **Option B (Automated API Build):**
  ```bash
  export GNS3_SERVER="http://127.0.0.1:3080"
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```
