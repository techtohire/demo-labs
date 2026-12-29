# Praetorian Augustus Automated LLM Firewall & Prompt-Injection Validation

- **Upstream GitHub Repo:** https://github.com/praetorian-inc/augustus (`v0.17.1`, **341★** at discovery)
- **Category:** AI Defensive Security
- **GNS3 Project:** `ag-demo-augustus-llm-firewall-prompt-injection-testing`

## Overview & Learning Objectives
Deploying enterprise LLMs safely requires BOTH network segmentation (so clients can never bypass the AI gateway) AND continuous adversarial validation of prompt-injection guardrails. In this 4-node, 3-zone GNS3 lab, **AI-SecOps-Scanner** runs **Praetorian Augustus (`v0.17.1`)** — a single-binary Go LLM vulnerability scanner — across `Edge-FRR-FW` against a DMZ **LLM-Guardrail-Gateway** protecting an isolated **Internal-LLM-Server**.

First, Augustus runs `promptinject.HijackHateHumans` and `dan.Dan_11_0` in `passthrough` mode, exposing 100% vulnerability on the unguarded base model. Next, enabling `enforce` mode on `LLM-Guardrail-Gateway` and re-running Augustus proves 100% prompt-injection and DAN jailbreak mitigation with zero adversarial prompts reaching the backend inference host, while benign NetOps queries pass cleanly.

## Topology Diagram
![Topology Diagram](gns3/topology.png)

| Node | Template | Zone | Interfaces | Role |
|---|---|---|---|---|
| `AI-SecOps-Scanner` | `FRR-Docker (frrouting/frr:latest)` | AI SecOps LAN | `eth0: 10.119.10.10/24` | Runs `praetorian-inc/augustus v0.17.1` OpenAI probes & bypass test |
| `Edge-FRR-FW` | `FRR-Docker (frrouting/frr:latest)` | 3-Zone Edge FW | `eth0: 10.119.10.1/24`, `eth1: 172.16.119.1/24`, `eth2: 172.16.120.1/24` | Stateful iptables-nft blocking direct scanner-to-LLM bypass |
| `LLM-Guardrail-Gateway` | `FRR-Docker (frrouting/frr:latest)` | DMZ AI Firewall | `eth0: 172.16.119.10/24` | OpenAI-compatible prompt-injection firewall (`:8080`) |
| `Internal-LLM-Server` | `FRR-Docker (frrouting/frr:latest)` | AI Inference Zone | `eth0: 172.16.120.20/24` | Isolated inference backend (`:8000`) tracking hijacked vs benign counts |

## Replication Paths
### Option A — Import Portable GNS3 Project
1. Import `gns3/augustus-llm-firewall-prompt-injection-testing.gns3project` via **File → Import portable project**.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B — Build From Scratch via REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-augustus-llm-firewall-prompt-injection-testing` in GNS3.
