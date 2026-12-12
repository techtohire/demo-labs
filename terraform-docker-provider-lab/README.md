# Terraform with the Docker Provider — Local NetOps IaC Lab

Infrastructure as code is not only for public clouds. The same `plan` and `apply` discipline used to manage AWS VPCs, Azure virtual networks, or cloud firewall rules works directly against a local Docker daemon through the `kreuzwerker/docker` Terraform provider. Practicing against a local daemon is the safest place to build state, drift-detection, and lifecycle habits before touching billable or shared cloud resources.

This lab provisions a two-tier local application topology (`nginx` web tier + `redis` data tier) on an isolated, internal Docker bridge network with deterministic static IP addresses, a persistent data volume, and zero published host ports.

> **Local state by design:** Terraform stores state locally in `terraform.tfstate` in this repository directory (gitignored). That is an intentional teaching choice for a self-contained single-operator lab—not a team production pattern. See [Honest Limits](#honest-limits).

---

## What Terraform Manages (and What It Does Not)

### Managed by Terraform (`tfdocker-lab-*`)

Terraform declares and tracks six resources in local state:

| Resource Address | Docker Object / Name | Purpose |
| --- | --- | --- |
| `docker_network.lab` | `tfdocker-lab-net` | Internal bridge network (`172.29.42.0/24`, gateway `172.29.42.1`) |
| `docker_volume.data` | `tfdocker-lab-redis-data` | Named persistent volume mounted at `/data` in the Redis container |
| `docker_image.web` | `nginx:1.27-alpine` | Local image pull/cache (`keep_locally = true`) |
| `docker_image.data` | `redis:7-alpine` | Local image pull/cache (`keep_locally = true`) |
| `docker_container.data` | `tfdocker-lab-data` | Redis 7 (`--appendonly yes`), static IP `172.29.42.20`, aliases `data`, `redis` |
| `docker_container.web` | `tfdocker-lab-web` | Nginx 1.27 with uploaded lab HTML, static IP `172.29.42.10`, aliases `web`, `nginx`, wired to data tier via env/labels |

### Not Managed by Terraform

- **The Docker daemon itself** (`/var/run/docker.sock`) and host networking or firewall rules.
- **Any pre-existing or unrelated Docker containers, networks, or volumes** on the host—Terraform only acts on resources tracked in its own state file, all prefixed with `tfdocker-lab-`.
- **Ephemeral verification toolbox containers** (`alpine:3.21` and `redis:7-alpine` invoked with `docker run --rm` during testing).
- **Application data inside Redis** beyond the lifecycle of the `tfdocker-lab-redis-data` volume itself.
- **Multi-host scheduling, clustering, or self-healing** (Terraform reconciles only when you run `plan`/`apply`).

---

## Resource Dependency Graph

```text
                        +------------------------+
                        |   provider "docker"    |
                        | unix:///var/run/docker |
                        +-----------+------------+
                                    |
        +-------------------+-------+-------+-------------------+
        |                   |               |                   |
        v                   v               v                   v
+---------------+   +---------------+ +---------------+ +---------------+
| docker_image  |   |docker_network | | docker_volume | | docker_image  |
|    .web       |   |     .lab      | |     .data     | |    .data      |
| nginx:1.27-   |   | tfdocker-lab  | | tfdocker-lab- | | redis:7-      |
| alpine        |   | -net (internal| | redis-data    | | alpine        |
| keep_locally  |   | 172.29.42.0/24| |               | | keep_locally  |
+-------+-------+   +---+---+-------+ +-------+-------+ +-------+-------+
        |               |   |                 |                 |
        |               |   +--------+--------+-----------------+
        |               |            |
        |               |            v
        |               |   +------------------------+
        |               |   |  docker_container.data |
        |               |   |   tfdocker-lab-data    |
        |               |   |   172.29.42.20         |
        |               |   |   aliases: data, redis |
        |               |   |   volume -> /data      |
        |               |   +-----------+------------+
        |               |               |
        |               |               | (DATA_TIER_HOST wiring)
        v               v               v
      +----------------------------------------+
      |          docker_container.web          |
      |            tfdocker-lab-web            |
      |            172.29.42.10                |
      |            aliases: web, nginx         |
      |            upload -> index.html        |
      +----------------------------------------+
```

---

## Repository Structure

```text
terraform-docker-provider-lab/
├── versions.tf               # Terraform >= 1.6.0 & kreuzwerker/docker = 3.9.0
├── variables.tf              # Network CIDR, static IPs, images, prefix, env
├── main.tf                   # Provider block + 6 Docker resources
├── outputs.tf                # Network, volume, container names, and static IPs
├── terraform.tfvars.example  # Documented override example
├── .terraform.lock.hcl       # Provider dependency lockfile
├── scripts/
│   ├── tf.sh                 # Native terraform or containerized hashicorp/terraform:1.9 wrapper
│   └── lab.sh                # Lifecycle helper (init, plan, up, test, down, clean, status, fmt, validate)
├── Makefile                  # Convenience targets delegating to ./scripts/lab.sh
├── tests/
│   └── run-tests.sh          # End-to-end 7-check automated verification suite
├── README.md                 # This documentation
└── narration.txt             # Short first-person walkthrough from observed run evidence
```

---

## Local Terraform Runtime and Operations

### Wrapper: `scripts/tf.sh`

`./scripts/tf.sh` abstracts how the Terraform CLI runs so the lab works identically whether or not native `terraform` is installed on the host:

1. If `terraform` is on `PATH`, `./scripts/tf.sh` executes it directly in the repository root.
2. Otherwise, it runs `hashicorp/terraform:1.9` via `docker run --rm`, mounting the repository root at `/workspace` (`-w /workspace`) and `/var/run/docker.sock:/var/run/docker.sock`, running as `$(id -u):<docker-gid>` with `HOME=/tmp` (and forwarding `TF_IN_AUTOMATION` when set). Generated files (`.terraform/`, `terraform.tfstate`) stay owned by your local user with zero root-owned artifacts.

### Operations: `scripts/lab.sh` and `Makefile`

Common lifecycle actions are exposed through `./scripts/lab.sh <command>` and mirrored in the `Makefile` (when `make` is installed):

| `Makefile` Target | Direct Command | Action |
| --- | --- | --- |
| `make up` | `./scripts/lab.sh up` | Runs `init` and `apply -auto-approve` to stand up the lab |
| `make plan` | `./scripts/lab.sh plan` | Runs `plan` against local state and live Docker daemon |
| `make test` | `./scripts/lab.sh test` | Executes `./tests/run-tests.sh` (Checks 1–7) |
| `make down` | `./scripts/lab.sh down` | Runs `destroy -auto-approve` to remove managed resources |
| `make clean` | `./scripts/lab.sh clean` | Destroys resources if state exists and removes `.terraform/`, `terraform.tfstate*`, `*.tfplan` |
| `make status` | `./scripts/lab.sh status` | Shows Terraform state, outputs, and live `tfdocker-lab-*` Docker objects |
| `make fmt` | `./scripts/lab.sh fmt` | Formats `.tf` files with Terraform `fmt` |
| `make validate` | `./scripts/lab.sh validate` | Validates HCL configuration syntax and schema |

---

## Full Lifecycle Walkthrough

All commands below run from the repository root using `./scripts/tf.sh` (or the `./scripts/lab.sh` / `make` equivalents).

### 1. Initialize, Format, and Validate

```bash
./scripts/tf.sh init
./scripts/tf.sh fmt -check
./scripts/tf.sh validate
```

`init` installs and verifies the pinned `kreuzwerker/docker` provider (`= 3.9.0`, tested against Docker Engine 29.10.1 / API 1.57, with `required_version = ">= 1.6.0"`) against `.terraform.lock.hcl`. `fmt -check` verifies canonical HCL formatting, and `validate` reports `Success! The configuration is valid.`

### 2. Plan and Apply

```bash
./scripts/tf.sh plan
./scripts/tf.sh apply -auto-approve
```

Terraform resolves the dependency graph (network, volume, and images first, then `docker_container.data`, then `docker_container.web`) and creates all six resources against `/var/run/docker.sock`:

```text
Apply complete! Resources: 6 added, 0 changed, 0 destroyed.
```

### 3. Inspect State, Wiring, and Idempotency

```bash
./scripts/tf.sh state list
./scripts/tf.sh show
./scripts/tf.sh output
./scripts/tf.sh plan -detailed-exitcode
```

- `state list` lists the exact six managed addresses:
  `docker_container.data`, `docker_container.web`, `docker_image.data`, `docker_image.web`, `docker_network.lab`, and `docker_volume.data`.
- `show` displays the full recorded attributes, including cross-tier wiring environment variables (`APP_ENV=lab`, `APP_TIER=web`, `DATA_TIER_HOST=tfdocker-lab-data`, `DATA_TIER_IP=172.29.42.20`, `DATA_TIER_PORT=6379`, `APP_TIER=data`, `REDIS_APPENDONLY=yes`, `LAB_NETWORK=tfdocker-lab-net`) and labels (`managed_by=terraform`, `lab=tfdocker-lab`, `app.tier`, `app.data_host`, `app.data_port`, `app.volume`).
- Running `plan -detailed-exitcode` immediately after `apply` exits `0` and reports:
  `No changes. Your infrastructure matches the configuration.`

### 4. Drift Exercise and Restoration

Simulating an out-of-band Docker CLI change removes the web container without telling Terraform:

```bash
docker rm -f tfdocker-lab-web
./scripts/tf.sh plan -detailed-exitcode
```

Terraform refreshes state against the live Docker daemon, detects that `tfdocker-lab-web` is missing, and exits with code `2`:

```text
# docker_container.web will be created
Plan: 1 to add, 0 to change, 0 to destroy.
```

Running `apply` reconciles only the drifted resource, after which HTTP access returns and a follow-up plan is clean again:

```bash
./scripts/tf.sh apply -auto-approve
# Apply complete! Resources: 1 added, 0 changed, 0 destroyed.

./scripts/tf.sh plan -detailed-exitcode
# exit code 0 — No changes. Your infrastructure matches the configuration.
```

> **Provider note (`docker stop` vs `docker rm -f`):** Both `docker stop tfdocker-lab-web` and `docker rm -f tfdocker-lab-web` produce exit code `2` and `Plan: 1 to add, 0 to change, 0 to destroy.` Because `docker_container.web` sets `must_run = true`, `kreuzwerker/docker` v3.9.0 removes an exited container during the `plan` refresh phase; using `docker rm -f tfdocker-lab-web` avoids any refresh-time side effect during `plan` and cleanly demonstrates read-only drift detection before `apply` restores the container.

### 5. Destroy and Clean Re-Apply

```bash
./scripts/tf.sh destroy -auto-approve
# Destroy complete! Resources: 6 destroyed.

./scripts/tf.sh apply -auto-approve
# Apply complete! Resources: 6 added, 0 changed, 0 destroyed.
```

`destroy` removes both containers, `tfdocker-lab-net`, and `tfdocker-lab-redis-data` while keeping the base images cached locally (`keep_locally = true`) and leaving unrelated Docker objects untouched. Re-applying from zero lab objects restores both tiers and all endpoints cleanly.

---

## Automated Test Evidence (Checks 1–7)

Running `./tests/run-tests.sh` (or `./scripts/lab.sh test` / `make test`) executes seven end-to-end checks against the live Docker daemon and exits `0` only if all seven pass:

| Check | What It Verifies | Observed Result |
| --- | --- | --- |
| **Check 1** | `init`, `validate`, and `fmt -check` | `PASS` — `Success! The configuration is valid.` and clean formatting |
| **Check 2** | Clean pre-state, `apply` creates 6 resources, `state list` & `show` wiring match, zero host port bindings | `PASS` — `6 added, 0 changed, 0 destroyed`, all 6 resources in state, `PortBindings` is `{}` on both containers |
| **Check 3** | Ephemeral `--rm` toolbox containers on `tfdocker-lab-net` verify web HTTP and Redis data tier | `PASS` — `alpine:3.21` gets `HTTP/1.1 200 OK` with lab HTML; `redis:7-alpine` gets `PING=PONG, SET=OK, GET=hello-terraform` |
| **Check 4** | Idempotent second `plan -detailed-exitcode` | `PASS` — exit code `0`, `No changes. Your infrastructure matches the configuration.` |
| **Check 5** | Live drift (`docker rm -f tfdocker-lab-web`), drift plan, `apply` restore, HTTP re-check, clean plan | `PASS` — exit code `2` (`Plan: 1 to add, 0 to change, 0 to destroy.`), `1 added` on apply, `HTTP/1.1 200 OK`, next plan exit code `0` |
| **Check 6** | `destroy -auto-approve` and post-destroy Docker inventory check | `PASS` — `6 destroyed`; remaining `tfdocker-lab-*` containers, networks, and volumes are all `none` |
| **Check 7** | Re-apply from clean state and re-verify HTTP + Redis from ephemeral toolboxes | `PASS` — `6 added`, `HTTP/1.1 200 OK`, Redis `PING=PONG, SET=OK, GET=rebuilt-cleanly` |

### Observed `./tests/run-tests.sh` Output

```text
Starting Terraform Docker Provider Lab test suite in /home/muse/ag-lab/terraform-docker-provider-lab

=== Check 1: init, validate, fmt -check ===
validate: Success! The configuration is valid.
[PASS] Check 1 — init, validate, and fmt -check all succeeded

=== Check 2: clean state, apply, state list, show wiring, zero host ports ===
Apply complete! Resources: 6 added, 0 changed, 0 destroyed.
terraform state list:
docker_container.data
docker_container.web
docker_image.data
docker_image.web
docker_network.lab
docker_volume.data
PortBindings (tfdocker-lab-web): {}
PortBindings (tfdocker-lab-data): {}
[PASS] Check 2 — clean pre-state, 6 resources created, state/show wiring verified, zero host port bindings

=== Check 3: ephemeral toolbox checks (HTTP web + Redis data) ===
HTTP GET http://tfdocker-lab-web/ -> HTTP/1.1 200 OK
Redis tfdocker-lab-data -> PING=PONG, SET=OK, GET=hello-terraform
[PASS] Check 3 — web HTTP 200 + lab HTML and Redis PING/SET/GET succeeded via ephemeral toolbox containers

=== Check 4: idempotent plan (-detailed-exitcode) ===
plan exit code: 0
No changes. Your infrastructure matches the configuration.
[PASS] Check 4 — second plan exited 0 and reported No changes

=== Check 5: live drift detection and restore ===
Mutating tfdocker-lab-web via: docker rm -f tfdocker-lab-web
drift plan exit code: 2
drift plan summary: Plan: 1 to add, 0 to change, 0 to destroy.
Apply complete! Resources: 1 added, 0 changed, 0 destroyed.
Post-restore HTTP GET http://tfdocker-lab-web/ -> HTTP/1.1 200 OK
post-restore plan exit code: 0
[PASS] Check 5 — drift detected (rc=2, Plan: 1 to add, 0 to change, 0 to destroy.), restored via apply, web healthy, next plan clean (rc=0)

=== Check 6: destroy and post-destroy Docker verification ===
Destroy complete! Resources: 6 destroyed.
Remaining tfdocker-lab-* containers: none
Remaining tfdocker-lab-* networks: none
Remaining tfdocker-lab-* volumes: none
[PASS] Check 6 — destroy succeeded and zero tfdocker-lab-* containers, networks, or volumes remain

=== Check 7: re-apply from clean and re-verify app endpoints ===
Apply complete! Resources: 6 added, 0 changed, 0 destroyed.
Re-apply HTTP GET http://tfdocker-lab-web/ -> HTTP/1.1 200 OK
Re-apply Redis tfdocker-lab-data -> PING=PONG, SET=OK, GET=rebuilt-cleanly
[PASS] Check 7 — re-apply from clean succeeded and HTTP + Redis checks passed again

=== Test Summary ===
Passed: 7/7
Failed: 0/7
OVERALL: PASS
```

---

## Honest Limits

- **Single local Docker daemon only:** The `kreuzwerker/docker` provider talks to one Docker engine endpoint (`unix:///var/run/docker.sock`). It provides no multi-node clustering, no workload scheduling, and no continuous control loop or health-based replacement like Kubernetes, Nomad, or Docker Swarm. If a container is stopped or removed out of band, nothing heals it until you run Terraform again.
- **Local state is a teaching choice, not a team practice:** Keeping `terraform.tfstate` on the local filesystem makes this lab zero-dependency and easy to inspect, but real multi-operator environments require a remote backend (such as S3, GCS, Azure Storage, or HCP Terraform) with state locking and access control. Remote backends and locking are intentionally out of scope here.
- **Image retention on destroy (`keep_locally = true`):** `docker_image.web` and `docker_image.data` set `keep_locally = true` so `terraform destroy` removes the managed containers, network, and volume without forcing repeated registry pulls on re-apply. Because of that setting, the base images remain cached in the local Docker image store after destroy.

---

## Safety and Fixtures

- **Private RFC1918 addressing:** All lab traffic stays inside the dedicated internal bridge network `tfdocker-lab-net` (`172.29.42.0/24`, gateway `172.29.42.1`), with static IPs `172.29.42.10` (`web`) and `172.29.42.20` (`data`).
- **Zero published host ports:** Neither container declares a `ports` block, and `docker inspect` confirms `HostConfig.PortBindings` is `{}` on both `tfdocker-lab-web` and `tfdocker-lab-data`.
- **No external credentials or cloud accounts:** Everything runs locally against `/var/run/docker.sock` with public container images and self-contained fixture HTML uploaded inline by Terraform (`upload` block).
- **Ephemeral toolbox verification:** Connectivity checks run inside disposable `docker run --rm` containers (`alpine:3.21` and `redis:7-alpine`) attached temporarily to `tfdocker-lab-net`.
- **Host isolation:** Every managed object uses the `tfdocker-lab-` prefix; neither Terraform nor `./tests/run-tests.sh` stops, removes, or prunes unrelated Docker resources on the host.

## Installation

**Prerequisites:** Linux or Windows with WSL 2 Ubuntu; Docker Engine (the lab's containers are created through the Docker socket); either a local Terraform 1.6.0 or newer, or nothing else, because `scripts/tf.sh` falls back to the `hashicorp/terraform:1.9` container image when `terraform` is not on your PATH.

```bash
# Ubuntu 24.04 (or Debian 12); WSL 2 Ubuntu works too
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
curl -fsSL https://get.docker.com | sudo sh        # Docker Engine + Compose v2 plugin
sudo usermod -aG docker "$USER"                     # log out and back in once
docker compose version
```

Optional local Terraform (otherwise the wrapper uses the container):

```bash
sudo apt-get install -y gnupg software-properties-common
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt-get update && sudo apt-get install -y terraform
terraform version
```

Pinned provider: `kreuzwerker/docker` 3.9.0 (`versions.tf`). It is downloaded by `terraform init`.

```bash
git clone https://github.com/techtohire/demo-labs.git
cd demo-labs/terraform-docker-provider-lab
```

```bash
cp terraform.tfvars.example terraform.tfvars    # edit values if you want
make up        # init + apply through scripts/lab.sh
make test      # runs tests/run-tests.sh
make down      # destroy the lab (use "make clean" for a full reset)
```
