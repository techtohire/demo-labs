# HashiCorp Vault Web GUI Hands-On Lab (Isolated Loopback Ubuntu 24.04 LTS VM)

Reusable lab scripts and configuration for installing official **HashiCorp Vault** (`v2.2.2`) on an isolated **Ubuntu 24.04 LTS** (`24.04.5 LTS`) virtual machine, binding the TCP listener strictly to loopback (`127.0.0.1:8200`), enabling the official Vault Web UI (`ui = true`), touring the live console, and running a non-destructive cleanup.

> **Safety Warning:** This is a local isolated lab only. Never expose an unhardened Vault listener (`tls_disable = 1`) to a LAN or public network, and never run Vault dev-server mode on a shared network. In production, always enable TLS with a valid certificate and restrict network access.

## Repository Contents

- `install.sh` — Installs official HashiCorp Vault from HashiCorp's signed APT repository (`apt.releases.hashicorp.com`), writes `/etc/vault.d/vault.hcl` with `ui = true`, Raft integrated storage (`/opt/vault/data`), and a loopback-only TCP listener (`127.0.0.1:8200`), and starts `vault.service`.
- `verify.sh` — Verifies the installed Vault version, `vault.service` systemd state, loopback-only sockets (`127.0.0.1:8200` and `127.0.0.1:8201`), initialization/seal/Raft status, HTTP 200 reachability of `http://127.0.0.1:8200/ui/` (via HTTP `HEAD`), and mode-`600` permissions on the local init file.
- `cleanup.sh` — Non-destructive cleanup that stops `vault.service` cleanly and verifies port `8200` is closed while leaving `/opt/vault/data`, the VM, and its virtual disk intact.
- `sample.env` — Redacted template showing environment variables used in the lab (contains no real secrets).
- `.gitignore` — Excludes `.env`, `vault-init.json`, unseal keys, root tokens, private keys, certificates, `vm/`, `*.vhdx`, `*.img`, `*.iso`, and state files.

## Lab Environment (Observed)

- **Hypervisor:** Hyper-V Generation 2 VM (`vault-web-gui-demo-vm`) stored under `E:\antigravity\demo-vms\vault-web-gui-demo-vm\`
- **Guest OS:** Ubuntu 24.04.5 LTS (`noble`)
- **Product:** HashiCorp Vault `v2.2.2` (`vault_2.2.2-1_amd64.deb` from `apt.releases.hashicorp.com`)
- **Storage Backend:** Raft integrated storage (`/opt/vault/data`, `node_id = "vault-lab-1"`)
- **Listener:** `127.0.0.1:8200` (loopback-only), `cluster_addr = "http://127.0.0.1:8201"`

## Quick Start (Inside the Isolated Ubuntu 24.04 LTS VM)

1. **Install official Vault and configure loopback + Web UI:**
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ./install.sh
   ```

2. **Initialize and unseal safely without printing secrets to the terminal:**
   ```bash
   mkdir -p ~/.vault-lab && chmod 700 ~/.vault-lab
   VAULT_ADDR=http://127.0.0.1:8200 vault operator init \
     -key-shares=5 -key-threshold=3 -format=json > ~/.vault-lab/vault-init.json
   chmod 600 ~/.vault-lab/vault-init.json

   for i in 0 1 2; do
     VAULT_ADDR=http://127.0.0.1:8200 vault operator unseal \
       "$(jq -r ".unseal_keys_b64[$i]" ~/.vault-lab/vault-init.json)" \
       | grep -E 'Sealed|Unseal Progress'
   done
   ```

3. **Verify the installation:**
   ```bash
   ./verify.sh
   ```

4. **Access the Vault Web UI over a local SSH loopback tunnel (from the host):**
   ```bash
   ssh -N -L 127.0.0.1:8200:127.0.0.1:8200 ubuntu@<VM_IP>
   ```
   Then open `http://127.0.0.1:8200/ui/` in your browser.

5. **Non-destructive cleanup (inside VM, then host):**
   ```bash
   ./cleanup.sh
   ```
   On the Windows host:
   ```powershell
   Stop-VM -Name vault-web-gui-demo-vm
   ```

## Real-World Note Observed During Verification

When checking `http://127.0.0.1:8200/ui/` with a plain `curl -s` GET request against Vault `v2.2.2`, `curl` returned exit code `18` (`transfer closed with 1046334 bytes remaining to read`). Switching `verify.sh` to an HTTP `HEAD` check (`curl -sI -o /dev/null -w '%{http_code}'`) cleanly returns `HTTP 200` without downloading the full front-end bundle.

## Official HashiCorp Documentation

- Install Vault: https://developer.hashicorp.com/vault/install
- Vault UI: https://developer.hashicorp.com/vault/docs/ui
- GUI Configuration: https://developer.hashicorp.com/vault/docs/configuration/ui
- TCP Listener Configuration: https://developer.hashicorp.com/vault/docs/configuration/listener/tcp
- Vault Configuration Parameters: https://developer.hashicorp.com/vault/docs/configuration
