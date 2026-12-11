# HashiCorp Nomad Plain-English Guide & Web GUI Lab

An isolated Ubuntu 24.04 LTS hands-on lab that demonstrates what HashiCorp Nomad is for—lightweight workload orchestration across a pool of servers—using the official HashiCorp APT package, a loopback-only configuration (`127.0.0.1`), and the official Nomad Web UI.

## What You Will Prove

1. **Desired State (`web-service.nomad.hcl`)**: Declare a lightweight HTTP web service at `count = 1` using the documented `raw_exec` task driver, `update`, and `restart` blocks.
2. **Scale 1 to 3**: Scale the `web` task group from 1 instance to 3 and watch Nomad place the new allocations on the client pool.
3. **Failure & Auto-Replacement**: Stop one running allocation and watch Nomad detect the loss and automatically start a replacement so 3 healthy copies stay up.
4. **Logs, Topology & Rolling Update**: Inspect live `stdout` logs, view placement in **Topology**, roll from `APP_VERSION = "v1"` to `APP_VERSION = "v2"` one allocation at a time (`max_parallel = 1`), and stop the job cleanly.

## Lab Safety & Cost Warning

- **Zero cloud spend**: Runs locally in an isolated Ubuntu 24.04 LTS virtual machine.
- **Loopback-only binding**: Nomad binds strictly to `127.0.0.1` (`4646` HTTP/UI, `4647` RPC, `4648` Serf) and the client allocates dynamic service ports on `lo` (`127.0.0.1`).
- **Never expose** an unhardened Nomad listener to a LAN or public network, and never run `nomad agent -dev` on a shared network.

## Files

- `install.sh` — Installs official HashiCorp Nomad from the HashiCorp APT repository on Ubuntu 24.04 LTS, writes `/etc/nomad.d/nomad.hcl` bound to `127.0.0.1` with `ui { enabled = true }`, and starts `nomad.service`.
- `web_service.py` — Lightweight Python 3 HTTP service that binds strictly to `127.0.0.1:${NOMAD_PORT_http}` and logs startup and HTTP requests to `stdout`.
- `web-service.nomad.hcl` — Declarative HCL job specification (`count = 1`, `update`, `restart`, `raw_exec`).
- `verify.sh` — Verifies Nomad version, systemd status, loopback-only listeners, server/client health, and HTTP 200 on `http://127.0.0.1:4646/ui/`.
- `cli-walkthrough.sh` — Reusable CLI walkthrough (dry-run by default with `EXECUTE=0`; set `EXECUTE=1` to run live).
- `cleanup.sh` — Non-destructive cleanup that stops the demo job and `nomad.service` without deleting any VM or disk files.
- `sample.env` — Redacted lab-only environment variable template (no real secrets).
- `.gitignore` — Excludes `.env`, keys, tokens, `vm/`, and `*.vhdx`.

## Quick Start (Inside Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh cli-walkthrough.sh
./install.sh
./verify.sh
```

Access the official Nomad Web UI from your host via an SSH local port forward:

```bash
ssh -N -L 127.0.0.1:4646:127.0.0.1:4646 nomadlab@<vm-ip>
```

Then open `http://127.0.0.1:4646/ui` in your browser.

### Optional CLI Walkthrough (Dry-Run First)

```bash
./cli-walkthrough.sh
EXECUTE=1 ./cli-walkthrough.sh
```

### Non-Destructive Cleanup

```bash
./cleanup.sh
```

## Official Documentation

- What is Nomad: https://developer.hashicorp.com/nomad/docs/what-is-nomad
- Install Nomad: https://developer.hashicorp.com/nomad/install
- Agent Configuration: https://developer.hashicorp.com/nomad/docs/configuration
- UI Configuration: https://developer.hashicorp.com/nomad/docs/configuration/ui
- Job Specification: https://developer.hashicorp.com/nomad/docs/job-specification
- Run Nomad Jobs: https://developer.hashicorp.com/nomad/docs/job-run
- Raw Fork/Exec Task Driver: https://developer.hashicorp.com/nomad/docs/deploy/task-driver/raw_exec
