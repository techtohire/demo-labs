## Lab Topology & Build Runbook

### Overview

The lab runs inside the Ubuntu 24.04 Hyper-V lab VM (`demo-lab`) using GNS3 `2.2.63` with KVM hardware acceleration. Every device in the topology is real — no simulators or mock NAPALM drivers are used:

- **`vyos-r1` & `vyos-r2`**: Official VyOS rolling nightly build (`2026.12.15-0019-rolling`), installed to a 4 GiB qcow2 base image with serial console and SSH enabled, driven via Nornir + `nornir_napalm` + `napalm-vyos`.
- **`frr-r3` & `frr-r4`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`) provisioned with cloud-init NoCloud seeds and the official Ubuntu `frr` package (`8.4.4-1.1ubuntu6.8`).
  - *Note on pre-existing FRR images*: Existing images `gp-lab-ubuntu-frr.qcow2` and `gp-lab-ubuntu-frr-r2.qcow2` in `~/GNS3/images/QEMU` were probed strictly read-only via a temporary copy-on-write overlay without modifying the base files; because their login credentials are unknown, those base images were left untouched and replaced by a reproducible Ubuntu 24.04 cloud image + `apt install frr` base image.
- **`ovs-sw1`**: Official Open vSwitch GNS3 Docker appliance (`gns3/openvswitch:latest`) providing the `10.10.0.0/24` management LAN across `eth0`–`eth4`.
- **`ctrl`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`) with cloud-init NoCloud seed, dual-homed to GNS3's built-in `NAT` node (`eth0`, DHCP on `192.168.122.0/24` for internet & LLM API access) and `ovs-sw1` (`eth1`, static `10.10.0.10/24`).

### Step-by-Step Build (Inside `demo-lab`)

1. **Install cloud-init seed tooling and pull the Open vSwitch appliance:**
   ```bash
   sudo apt-get update && sudo apt-get install -y cloud-image-utils
   docker pull gns3/openvswitch:latest
   ```

2. **Download and verify the pinned VyOS rolling nightly ISO:**
   ```bash
   ./topology/download_vyos.sh
   ```
   Verifies tag `2026.12.15-0019-rolling` against SHA-256 `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750`.

3. **Install VyOS to a clean 4 GiB qcow2 base image (serial console + SSH enabled):**
   ```bash
   python3 ./topology/install_vyos.py
   ```
   Produces `~/GNS3/images/QEMU/vyos-rolling-2026.12.15-0019-rolling.qcow2` with Serial console default, `vyos` lab password, and SSH enabled on port 22.

4. **Build the Ubuntu 24.04 `ctrl` and `frr` base qcow2 images:**
   ```bash
   ./topology/build_ubuntu_frr_base.sh
   ```
   Downloads official `ubuntu-24.04-server-cloudimg-amd64.img` (`release-20261213`), verifies SHA-256 `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2`, prepares `ubuntu-24.04-ctrl-20261213.qcow2` (10 GiB), and bakes `frr` into `ubuntu-24.04-frr-20261213.qcow2` (6 GiB).

5. **Create, cable, start, and bootstrap the GNS3 project via the GNS3 v2 REST API:**
   ```bash
   python3 ./topology/build_gns3.py
   ```
   - Starts `gns3server` if not already running (reads auth dynamically from `~/.config/GNS3/2.2/gns3_server.conf`).
   - Builds per-node NoCloud seed ISOs (`ctrl-seed.iso`, `frr-r3-seed.iso`, `frr-r4-seed.iso`) injecting `~/.ssh/id_ed25519.pub`.
   - Creates project `nornir-napalm-copilot` with clean GUI coordinates, creates all 6 nodes + `nat0`, wires all 11 links per `topology/addressing.md`, and starts all nodes.
   - Bootstraps `vyos-r1` (`10.10.0.11/24`) and `vyos-r2` (`10.10.0.12/24`) via their GNS3 serial consoles and prints `ctrl`'s NAT DHCP IP.

6. **Provision the `ctrl` Python virtual environment and copy `.env` (mode `600`):**
   ```bash
   CTRL_IP="<ctrl-nat-ip>"
   scp ~/copilot-lab/.env netops@${CTRL_IP}:~/copilot-lab/.env
   ssh netops@${CTRL_IP} "chmod 600 ~/copilot-lab/.env"
   scp copilot/requirements.txt netops@${CTRL_IP}:~/copilot-lab/requirements.txt
   ssh netops@${CTRL_IP} "python3 -m venv ~/copilot-lab/.venv && ~/copilot-lab/.venv/bin/pip install --upgrade pip && ~/copilot-lab/.venv/bin/pip install -r ~/copilot-lab/requirements.txt setuptools==75.8.2"
   ```
   *(Pinning `setuptools==75.8.2` preserves `pkg_resources` required by `napalm==5.0.0` on Python 3.12, and `napalm-vyos==0.2.1` is the latest release on PyPI.)*

7. **Verify `ctrl` reachability to all 4 routers and the LLM endpoint (redacted):**
   ```bash
   ssh netops@${CTRL_IP} "for ip in 10.10.0.11 10.10.0.12 10.10.0.13 10.10.0.14; do ping -c1 -W2 \$ip >/dev/null && echo \$ip OK; done"
   ```
   Verify `/v1/models` returns HTTP `200` from `ctrl` without echoing `LLM_BASE_URL` or `LLM_API_KEY`.
