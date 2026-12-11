# NetBox MCP Server Hands-On: Query Your Source of Truth With an LLM (Local Lab)

Video: https://youtu.be/fNK0p354VXM

A self-contained, loopback-only (`127.0.0.1`) hands-on lab for the official **NetBox MCP Server (`v1.5.0`)** connected to an isolated **NetBox Community `4.7.5`** instance in Docker and a local Ollama LLM (`qwen3:8b`). All inventory data uses synthetic RFC 5737 documentation IPv4 ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.lab.internal` hostnames.

## Upstream Repository

- **Upstream URL:** https://github.com/netboxlabs/netbox-mcp-server
- **Commit SHA copied:** `4c6d9bca8a72a070eacfaccb596039d08d22613d` (v1.5.0)
- **Local copy:** `upstream/netbox-mcp-server/` (0.74 MB; `.git` removed; no files skipped)

## What This Lab Demonstrates

- **5 Read-Only MCP Tools:** `netbox_get_objects`, `netbox_get_object_by_id`, `netbox_get_changelogs`, `netbox_search_objects`, and `netbox_get_available_prefixes` (zero write/delete tools exposed).
- **Field Filtering (`?fields=`):** Measured **61.8% to 75.1% payload size reduction** (9,812 bytes down to 3,746 bytes and 2,441 bytes for 4 Ashburn devices).
- **Multi-Step VRF-Aware IPAM Planning:** Looking up parent prefix `192.0.2.0/24` (`id=1`, `CORP-VRF`), verifying via `netbox_get_object_by_id`, and finding free `/26` blocks with `netbox_get_available_prefixes` (plus observing VRF-scoped free-space behavior vs `DMZ-VRF`).
- **Fleet Audit & Change Log Correlation:** Surfacing non-active devices (`br-sw-01.lab.internal` Offline RMA, `fw-edge-02.lab.internal` Staged), running global search, and inspecting `prechange_data`/`postchange_data` audit diffs (`CHG-2026-412`, `CHG-2026-415`).
- **Real Troubleshooting:** HTTP `401 Unauthorized` when `MCP_AUTH_TOKEN` is missing, strict v1.5.0 `app_label.model` validation (`dcim.device` vs legacy `devices`), and honest 8B local model filter behavior.

## Installation (Step by Step)

### Prerequisites
- Docker & Docker Compose
- Python 3.11+ (tested with Python 3.12.10)
- Optional: Local Ollama (`qwen3:8b`) on `127.0.0.1:11434`

### 1. Start the Isolated NetBox 4.7.5 Stack
```bash
cd lab
docker compose up -d
```
Wait for `remake-nb-netbox` on `http://127.0.0.1:18080` to report healthy (first-boot migrations take ~4–6 minutes).

### 2. Create Admin and Read-Only API Tokens in NetBox 4.7.5
Create a read-write token for initial seeding and a dedicated **read-only** (`write_enabled=False`) token for `netbox-mcp-server` in the NetBox UI (`http://127.0.0.1:18080/user/api-tokens/`) or via Django `manage.py shell`. Store them in environment variables — never commit real tokens to Git.

### 3. Install `netbox-mcp-server` v1.5.0
```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -e ./upstream/netbox-mcp-server httpx
netbox-mcp-server --help
```

### 4. Seed Synthetic RFC 5737 Inventory
```bash
export NETBOX_URL="http://127.0.0.1:18080/"
export SUPERUSER_API_TOKEN="<YOUR_ADMIN_TOKEN>"
python lab/seed_netbox.py
```

## Running the Scenarios

1. Copy `lab/.env.example` to `.env` and fill in your local read-only NetBox token and a random `MCP_AUTH_TOKEN`.
2. Start the MCP server in HTTP mode (or use `TRANSPORT=stdio` for Claude Desktop/Code):
   ```bash
   NETBOX_URL=http://127.0.0.1:18080/ \
   NETBOX_TOKEN=<NETBOX_READONLY_TOKEN> \
   TRANSPORT=http HOST=127.0.0.1 PORT=18081 \
   MCP_AUTH_TOKEN=<MCP_BEARER_TOKEN> \
   VERIFY_SSL=false \
   netbox-mcp-server
   ```
3. Run the automated scenario & edge-case suite:
   ```bash
   SUPERUSER_API_TOKEN=<NETBOX_READONLY_TOKEN> python lab/run_scenarios.py
   ```
4. Review captured outputs and screenshots in `evidence/`:
   - `evidence/01-seed.txt`
   - `evidence/02-mcp-scenarios.json`
   - `evidence/ui-01-devices.png`, `evidence/ui-02-prefixes.png`, `evidence/ui-03-changelogs.png`

## Safety & Cleanup

- All services bind strictly to `127.0.0.1`.
- Never expose `TRANSPORT=http` on `0.0.0.0` without `MCP_AUTH_TOKEN` (or `TOKEN_PASSTHROUGH=true`) and TLS termination.
- Stop the lab stack without deleting volumes: `docker compose stop`.
