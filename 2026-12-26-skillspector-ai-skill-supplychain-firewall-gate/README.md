# NVIDIA SkillSpector AI Agent Skill Supply-Chain Inspection Gate — GNS3 Lab

## Featured Open-Source Project
- **Upstream Repository:** [NVIDIA/SkillSpector](https://github.com/NVIDIA/SkillSpector)
- **Category:** AI Defensive Security
- **Version Tested:** `SkillSpector v2.14.0` (Apache-2.0)
- **Stars at Discovery:** 30,749+ stars (NVIDIA's open-source AI agent skill security scanner detecting prompt injection, reverse shells, data exfiltration, credential harvesting, and MCP supply-chain risks across Claude Code, Codex, and Cursor skills via YARA, Tree-Sitter AST, and 18+ static rules — completely offline with `--no-llm`)

## Learning Objectives
1. Enforce a **mandatory zero-trust hairpin firewall** on `Edge-FRR-FW` (`iptables-nft`) so `AI-Agent-Workstation` (`10.149.10.10`) can NEVER reach `Skill-Registry-Origin` (`10.149.20.10:8080`) directly — every AI skill ZIP must pass through `SkillSpector-Gate` (`10.149.30.10:9000`).
2. Inspect 5 real AI agent skill ZIPs inline with **NVIDIA SkillSpector v2.14.0** (`--no-llm --format json`):
   - **2 Clean Skills** (`netops-bgp-health.zip`, `ospf-doc-formatter.zip`) pass with `score=0`, `SAFE` (`HTTP 200`).
   - **3 Poisoned Supply-Chain Skills** (`poisoned-revshell.zip`, `prompt-injection-exfil.zip`, `mcp-credential-stealer.zip`) are **quarantined (`HTTP 403`)** with structured YARA/prompt-injection/exfiltration findings logged to `/alerts`.
3. Capture live Agent LAN wire traffic (`captures/skillspector-agent-lan.pcap`) proving zero malicious skill payloads, zero direct bypasses, and zero WAN packets ever reach the developer/agent workstation.

## Topology Diagram
![NVIDIA SkillSpector AI Supply-Chain Firewall Gate Topology](gns3/topology.png)

## Node, Interface & IP Addressing Table
| Node | Template | Role | Interfaces & IPs | Notes |
| --- | --- | --- | --- | --- |
| `AI-Agent-Workstation` | `FRR - LabForge` | AI Agent / Developer Host | `eth0: 10.149.10.10/24` (gw `10.149.10.1`) | Fetches skills only via `10.149.30.10:9000` |
| `Edge-FRR-FW` | `FRR - LabForge` | Zero-Trust Hairpin Firewall | `eth0: .10.1`, `eth1: .30.1`, `eth2: .20.1`, `eth3: 198.51.100.1` | `iptables-nft` drops direct bypass & WAN |
| `SkillSpector-Gate` | `BIRD - LabForge` | Inline NVIDIA SkillSpector Gate | `eth0: 10.149.30.10/24` (gw `10.149.30.1`) | `SkillSpector v2.14.0` on `:9000` + `/alerts` |
| `Skill-Registry-Origin` | `FRR - LabForge` | Upstream AI Skill Registry | `eth0: 10.149.20.10/24` (gw `10.149.20.1`) | Serves 2 clean + 3 poisoned ZIPs on `:8080` |
| `WAN-Attacker` | `FRR - LabForge` | External Untrusted Host | `eth0: 198.51.100.20/24` (gw `198.51.100.1`) | Blocked cold at `Edge-FRR-FW eth3` |

## Prerequisites
- GNS3 2.2.x server at `GNS3_SERVER` (default `http://127.0.0.1:3080`) with `FRR - LabForge` and `BIRD - LabForge` Docker templates.
- Host tools: `python3`, `docker`, `uv`.
- Stage a portable Python 3.12 + `skillspector==2.14.0` directory and export `SKILLSPECTOR_PORTABLE_DIR`:
  ```bash
  uv python install cpython-3.12-linux-x86_64-gnu
  PYROOT=$(dirname $(dirname $(readlink -f $(uv python find --managed-python 3.12))))
  mkdir -p /tmp/skillspector-portable && cp -a "$PYROOT" /tmp/skillspector-portable/py312
  uv pip install --python /tmp/skillspector-portable/py312/bin/python3 --target /tmp/skillspector-portable/site skillspector==2.14.0
  export SKILLSPECTOR_PORTABLE_DIR=/tmp/skillspector-portable
  ```

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3 select **File → Import portable project**, import `gns3/skillspector-ai-skill-supplychain-firewall-gate.gns3project`, start all 5 nodes, then run `python3 scripts/setup_lab.py`.
- **Option B (Build From Scratch via REST API):**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```

## Step-by-Step Demo Commands & Verification
```bash
python3 scripts/verify.py
```
Expected result: `SUMMARY: 6/6 PASS` (archived in `captures/verify-output.txt`, `captures/skillspector-alerts.json`, and `captures/skillspector-agent-lan.pcap`).

## Troubleshooting & Cleanup
- **SkillSpector startup slow:** First `skillspector scan` compiles YARA rules and takes ~3 seconds per skill; `verify.py` uses a 60s HTTP timeout.
- **Cleanup:** Stop all 5 nodes and close the `ag-demo-skillspector-ai-skill-supplychain-firewall-gate` GNS3 project when done.
