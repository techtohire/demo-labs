# Zero-Trust AI Agent Policy Gateway, Prompt-Injection Shield & Kill Switch with `microsoft/agent-governance-toolkit`

- **Category:** AI Defensive Security
- **Upstream Project:** [`microsoft/agent-governance-toolkit`](https://github.com/microsoft/agent-governance-toolkit) (`v4.1.0`, **6,862★**) — Policy enforcement, cryptographic agent identity (`AgentMesh`), prompt-injection detection (`Agent OS`), and execution `KillSwitch` (`Hypervisor`) covering all 10 OWASP Agentic Top 10 risks
- **GNS3 Project Name:** `ag-demo-microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab`

## Overview & Learning Objectives

Autonomous AI agents managing routers, firewalls, and cloud infrastructure create severe new attack surfaces: spoofed agent identities, prompt injection hijacking tool arguments, privilege escalation beyond least-privilege scopes, and runaway agent loops that need an instant emergency kill switch.

This 6-node GNS3 lab deploys Microsoft's **`agent-governance-toolkit v4.1.0`** behind a mandatory hairpin `iptables-nft` firewall to enforce **four real zero-trust security gates** before any AI agent command can touch `Core-Router-API`:
1. **Network-Layer Hairpin Enforcement:** `Edge-Firewall-FRR` drops any direct connection from the AI Agent LAN (`10.176.10.0/24`) to the Protected Core (`10.176.30.0/24`).
2. **Cryptographic Ed25519 DID Verification (`agentmesh.AgentIdentity`):** Every tool call must carry a valid Ed25519 signature bound to a registered `did:mesh:...` identity; forged or tampered calls are rejected (`HTTP 403`).
3. **Prompt-Injection Defense (`agent_os.PromptInjectionDetector`):** Jailbreak and exfiltration prompts embedded in tool arguments are caught in-line (`ThreatLevel.HIGH` -> `HTTP 403`).
4. **Scoped Capability Gate + Emergency `hypervisor.KillSwitch` + Tamper-Evident Merkle `agentmesh.AuditChain`:** Out-of-scope destructive actions (`netops:flush_acl`) are denied (`403`), authenticated `X-API-Key` kill-switch revocation (`401/200`) immediately terminates an active DID, every decision is sealed into a cryptographically verifiable hash chain (`verify_chain() == True`), and `Core-Router-API` proves **zero** unauthorized or injected commands ever arrive!

---

## Topology & Addressing

![Topology](gns3/topology.png)

| Node | GNS3 Template | Role | Interface(s) |
| --- | --- | --- | --- |
| `AI-NetOps-Agent` | `BIRD - LabForge` | Authorized AI Agent (`did:mesh:...`, Ed25519 signing, `netops:read_bgp`) | `eth0: 10.176.10.10/24` (gw `.10.1`) |
| `Rogue-Unverified-Agent` | `FRR - LabForge` | Untrusted host testing direct Core bypass (DROPPED) | `eth0: 10.176.10.20/24` (gw `.10.1`) |
| `Agent-LAN-Switch` | `Ethernet switch` | AI Workload LAN L2 switch (`10.176.10.0/24`) | `port0..2` |
| `Edge-Firewall-FRR` | `FRR - LabForge` | Mandatory hairpin `iptables-nft` L3 firewall | `eth0: .10.1`, `eth1: .20.1`, `eth2: .30.1` |
| `AGT-Governance-Gateway` | `BIRD - LabForge` | `microsoft/agent-governance-toolkit v4.1.0` Zero-Trust Gateway (`:8080`) | `eth0: 10.176.20.10/24` (gw `.20.1`) |
| `Core-Router-API` | `FRR - LabForge` | Protected Core NetOps API (`:8000`, logs executed calls) | `eth0: 10.176.30.10/24` (gw `.30.1`) |

---

## Prerequisites & Replication

- Local GNS3 server (`GNS3_SERVER`, default `http://127.0.0.1:3080`) with `FRR - LabForge` and `BIRD - LabForge` templates
- Portable Python 3.12 (`AGT_PY_DIR`) and `agent-governance-toolkit[full]` (`v4.1.0`) site-packages (`AGT_SITE_PACKAGES`)

### Option A — Import Portable GNS3 Project
Import `gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3project`, start all 6 nodes, and run `setup_lab.py` + `verify.py`.

### Option B — Build Fresh via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
export AGT_PY_DIR=/path/to/portable/py312
export AGT_SITE_PACKAGES=/path/to/agt-site-packages

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

---

## Key Files

- [`gns3/topology.json`](gns3/topology.json), [`gns3/topology.svg`](gns3/topology.svg), [`gns3/topology.png`](gns3/topology.png)
- [`gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3project`](gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3project) & [`gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3`](gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3)
- [`configs/agt_gateway.py`](configs/agt_gateway.py) & [`configs/core_router_api.py`](configs/core_router_api.py)
- [`scripts/build_gns3_lab.py`](scripts/build_gns3_lab.py), [`scripts/setup_lab.py`](scripts/setup_lab.py), [`scripts/verify.py`](scripts/verify.py)
- [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/agt-audit-and-core-proof.json`](captures/agt-audit-and-core-proof.json), [`captures/agt-governance-dmz.pcap`](captures/agt-governance-dmz.pcap)

---

## Cleanup

Stop all nodes and close `ag-demo-microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab` in GNS3 when finished.
