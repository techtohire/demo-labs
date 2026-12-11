# Infrahub Live Lab — Git-Style Network Source of Truth (2026-12-09-infrahub)

Hands-on lab demonstrating [Opsmill Infrahub](https://github.com/opsmill/infrahub) (`1.12.5`) running locally via Docker Compose on Ubuntu 24.04: custom YAML network schemas, synthetic RFC 5737 inventory seeding, Git-style branching for both data and schema evolution, database-level uniqueness constraint enforcement, Proposed Changes, branch-aware GraphQL router config generation, and atomic branch merges.

> **Lab-Only Notice:** Everything in this lab runs strictly locally on `127.0.0.1:8000` inside an isolated Ubuntu 24.04 lab VM using synthetic hostnames (`*.lab.internal`) and RFC 5737 documentation IP blocks (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).

## Upstream Project

- Repository: https://github.com/opsmill/infrahub
- Official Docker Compose quickstart: https://infrahub.opsmill.io
- Docs: https://docs.infrahub.app

## Versions Tested

| Component | Version |
|---|---|
| Infrahub (`registry.opsmill.io/opsmill/infrahub`) | `1.12.5` |
| Neo4j (`neo4j`) | `2026.05.0-community` |
| PostgreSQL (`postgres`) | `18-alpine` |
| RabbitMQ (`rabbitmq`) | `4.2.1-management` |
| Redis (`redis`) | `8.4.0` |
| `infrahub-sdk[ctl]` (`infrahubctl`) | `1.24.0` |
| Python | `3.12.3` |

## Quick Start

```bash
# 1. Download official Docker Compose file and start the stack
curl -fsSL https://infrahub.opsmill.io -o docker-compose.yml
docker compose -p infrahub up -d

# Wait for Infrahub API health on 127.0.0.1:8000
curl -sS http://127.0.0.1:8000/api/info

# 2. Install infrahubctl and Python SDK with uv
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'infrahub-sdk[ctl]'
source .venv/bin/activate

# 3. Configure local lab credentials (default Docker Compose quickstart credentials)
export INFRAHUB_ADDRESS="http://127.0.0.1:8000"
export INFRAHUB_USERNAME="admin"
export INFRAHUB_PASSWORD="infrahub"

# 4. Load custom baseline schema and seed RFC 5737 inventory on main
infrahubctl schema load lab/schemas/network_core.yml
python lab/scripts/seed_inventory.py

# 5. Branch, evolve schema on the branch, test duplicate-IP failure, and stage change
infrahubctl branch create add-branch-wan-bgp
infrahubctl schema load --branch add-branch-wan-bgp lab/schemas/network_core_v2.yml
python lab/scripts/branch_change.py --branch add-branch-wan-bgp --duplicate-ip-test
python lab/scripts/branch_change.py --branch add-branch-wan-bgp
python lab/scripts/create_proposed_change.py \
  --source add-branch-wan-bgp \
  --name "Add branch-rtr-01 and BGP max-prefix schema"

# 6. Compare branch-aware GraphQL config rendering, validate, and merge
python lab/scripts/render_configs.py --branch main --device branch-rtr-01
python lab/scripts/render_configs.py --branch add-branch-wan-bgp --device branch-rtr-01
infrahubctl branch validate add-branch-wan-bgp
infrahubctl branch merge add-branch-wan-bgp
python lab/scripts/render_configs.py --branch main --device branch-rtr-01
```

## Observed Results

- **Schema-as-Code:** `lab/schemas/network_core.yml` created `InfraSite`, `InfraDevice`, `InfraInterface`, and `InfraBgpSession` with automatic Web UI views, Schema Visualizer (`/schema`), and GraphQL API (`/graphql`).
- **Branch Schema Evolution:** Loading `lab/schemas/network_core_v2.yml` with `--branch add-branch-wan-bgp` added `maintenance_window` (`InfraDevice`) and `max_prefixes` (`InfraBgpSession`) exclusively on the branch (`Has Schema Changes: True`) while keeping `main` untouched.
- **Database Constraint Enforcement:** Intentionally assigning duplicate `mgmt_ip` `192.0.2.10/32` failed immediately with `UNIQUENESS_VIOLATION: Violates uniqueness constraint 'mgmt_ip'`.
- **Branch-Aware GraphQL Config Generation:** Querying `/graphql/main` returned 4 devices (0 match for `branch-rtr-01`), while `/graphql/add-branch-wan-bgp` returned 5 devices and rendered the complete FRRouting `eth0` and `router bgp 65210` stanza prior to merge; after `infrahubctl branch merge`, `/graphql/main` served all 5 devices including `branch-rtr-01.lab.internal`.

## Honest Limits Observed

- **Resource footprint:** The official Docker Compose stack runs 8 containers (Neo4j, PostgreSQL, RabbitMQ, Redis, Prefect server + 2 workers, and Infrahub server), requiring ~15 GB RAM for smooth lab operation.
- **Schema-first setup:** Infrahub ships lean by design; teams either adopt Opsmill's schema library or design custom YAML models upfront rather than getting an opinionated built-in DCIM catalog on day one.

## Files Included

- `lab/schemas/network_core.yml` — baseline 4-object network schema
- `lab/schemas/network_core_v2.yml` — evolved schema adding `maintenance_window` and `max_prefixes`
- `lab/scripts/seed_inventory.py` — seeds synthetic RFC 5737 sites, devices, interfaces, and BGP sessions
- `lab/scripts/branch_change.py` — stages a branch router change + `--duplicate-ip-test` uniqueness failure demo
- `lab/scripts/create_proposed_change.py` — creates a `CoreProposedChange` linking a feature branch to `main`
- `lab/scripts/render_configs.py` — queries `/graphql/<branch>` and renders IOS-XE / FRRouting interface & BGP configs
