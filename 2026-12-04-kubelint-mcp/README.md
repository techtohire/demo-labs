# kubelint-mcp - an AI agent secures Kubernetes manifests, offline (local lab)

Companion lab for the Network Technician video: https://youtu.be/2ZXNgCEa-LU

- Upstream project: https://github.com/0xmortuex/kubelint-mcp
- Upstream source copy: `upstream/kubelint-mcp/` (copied from https://github.com/0xmortuex/kubelint-mcp at commit `e455ad73d28247d0e3223fe60b43cc835519b42b`; default-branch HEAD at staging (the demo used a local source copy; exact commit not recorded))
- Pinned ref: `e455ad73d28247d0e3223fe60b43cc835519b42b`

## What the demo does

In this hands-on demo an AI agent reviews Kubernetes manifests for security using kubelint-mcp, an open-source MCP server that lints manifests statically. It runs entirely offline: it reads the YAML files directly, never talks to a cluster, and never runs kubectl. The agent is a standard hosted model driving kubelint-mcp over the Model Context Protocol.

The synthetic manifests describe an admin portal and are deliberately insecure: the pod runs with host networking, the container is privileged, the Service is a LoadBalancer exposing the admin port to the internet with no source restriction, and the namespace has no NetworkPolicy, so every pod can talk to every other pod. The agent asks for an overview, lints the manifests, and gets six findings: two errors, one warning, and three info. It explains the real-world blast radius of each, and why a privileged, host-networked pod that is also reachable from the internet is close to a worst case.

Then the agent fixes the manifests with minimal, surgical edits (kubelint-mcp itself is read-only, so the agent applies the changes with its own sandboxed file-edit tools, disclosed on screen). It disables host networking and the privileged flag, restricts the LoadBalancer to the intended admin network using a documentation address range, and writes a new default-deny NetworkPolicy plus an allow-only-admin-ingress rule. A rescan comes back with zero errors and zero warnings; the two findings that remain are info-level hardening follow-ups.

Only real captured output is shown.

## What is synthetic or shimmed

manifests/admin-portal.yaml - Namespace edge + Deployment (replicas 2, nginx:1.27.3, port 8443) +
ServiceAccount + Service. Deliberately: hostNetwork: true (K8S1012 error), privileged: true
(K8S1005 error), Service type LoadBalancer with NO loadBalancerSourceRanges exposing 8443 (K8S1028
warning), and no NetworkPolicy in ns edge (K8S1030 info). Everything else pre-hardened (seccomp,
resources, probes, runAsNonRoot, allowPrivilegeEscalation:false, readOnlyRootFilesystem, drop ALL
caps, PSA label, SA token not automounted) so the ONLY error/warning findings are the 4 targets.
NOTE: K8S1028 is suppressed if loadBalancerSourceRanges is already set - leave it off to make the
LB exposure fire.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.10 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.10+ (used 3.12 via uv). `mcp>=2.0.0`, `pyyaml`. For the agent harness: `openai` + an
  OPENAI_API_KEY (box has one; model gpt-4.1).

### Install steps (as used in the demo)

**Install (from source - not on PyPI)**

```
git clone --depth 1 https://github.com/0xmortuex/kubelint-mcp.git
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install ./kubelint-mcp "mcp>=2.0.0" openai
kubelint-mcp --dir <manifests-dir>   # stdio MCP server
```

### Versions recorded

- Upstream: `e455ad73d28247d0e3223fe60b43cc835519b42b` (default-branch HEAD at staging (the demo used a local source copy; exact commit not recorded))
- Python / Node / tool versions mentioned in the notes: `Python 3.10`, `mcp>=2.0.0`, `python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run it as an AI agent (what the demo does)**

kubelint-mcp is READ-ONLY, so drive it with a tool-calling LLM that ALSO has file-edit tools to
apply fixes. The harness (agent.py): an MCP stdio client connects gpt-4.1 to the kubelint tools,
plus three sandboxed local tools - read_file, apply_edit(path, old, new) [surgical, exact-unique
replace], create_file(path, content) [new files only]. System prompt tells it to lint, explain the
blast radius, make MINIMAL edits (never rewrite whole files / never drop fields), and re-lint until
0 error + 0 warning. IMPORTANT: give it apply_edit, NOT a whole-file write tool - with write_file
warnings. apply_edit forces surgical changes.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/kubelint-mcp/`: copy of the upstream repository (no `.git`) at `e455ad73d28247d0e3223fe60b43cc835519b42b`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `kubelint-mcp/tests/test_features.py`
  - `kubelint-mcp/tests/test_rules_bad.py`
