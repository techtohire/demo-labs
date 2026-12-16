## Lab Topology & Build Runbook

### Overview

The lab runs live inside the Ubuntu 24.04 Hyper-V vee em (`demo-lab`) using GNS3 `2.2.63` with KVM hardware acceleration. Every router, switch, host, and CI node in the topology is real — no simulators or saved config mocks are used:

- **`vyos-r1` & `vyos-r2`**: Official VyOS rolling nightly build (`2026.12.15-0019-rolling`), installed to a 4 GiB qcow2 base image with serial console and SSH enabled.
- **`frr-core`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`) baked with official Ubuntu `frr` running OSPF Area 0 toward `vyos-r1` and eBGP AS `65001` toward `vyos-r2`.
- **`ovs-br1`**: Official Open vSwitch GNS3 Docker appliance (`gns3/openvswitch:latest`) switching the `10.20.0.0/24` branch LAN (`br0`).
- **`ci`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`, 2 vCPU, 2048 MB RAM, 12 GiB disk) baked with `git`, Python 3 (`pip`, `venv`, `paramiko`, `requests`, `yaml`), `jq`, `curl`, and `openssh-client`. Hosts the bare Git repository, change pipeline (`post-receive`), pinned Robot Framework + Scrapli venv, and deployer/rollback scripts on `10.20.0.50`.
- **`client1`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`, 1 vCPU, 768 MB RAM, 6 GiB disk) on `10.20.0.10/24` for post-change reachability checks.

### Step-by-Step Build (Inside `demo-lab`)

1. **Install cloud-init tooling and pull the Open vSwitch appliance:**
   ```bash
   sudo apt-get update && sudo apt-get install -y cloud-image-utils python3-pexpect python3-requests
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
   Produces `~/GNS3/images/QEMU/vyos-rolling-2026.12.15-0019-rolling.qcow2`.

4. **Build the Ubuntu 24.04 base qcow2 images (`ci`, `frr-core`, `host`):**
   ```bash
   ./topology/build_ubuntu_images.sh
   ```
   Downloads `ubuntu-24.04-server-cloudimg-amd64.img` (`release-20261213`), verifies SHA-256 `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2`, and bakes the `ci` (12 GiB), `frr` (6 GiB), and `host` (6 GiB) base images.

5. **Create, wire, start, and bootstrap GNS3 project `robot-scrapli-qwen-assurance`:**
   ```bash
   python3 ./topology/build_gns3.py
   ```
   - Ensures `gns3server` is running (reads credentials dynamically from `~/.config/GNS3/2.2/gns3_server.conf`).
   - Generates `demo-lab`'s `~/.ssh/id_ed25519` keypair if absent and builds per-node cloud-init NoCloud seed ISOs (`rf-ci-seed.iso`, `rf-frr-core-seed.iso`, `rf-client1-seed.iso`).
   - Creates all 8 nodes with clean GUI coordinates (including zero-RAM built-in `far-sw1` to keep `vyos-r2 eth1` carrier UP), wires all 7 links, starts all nodes, bootstraps `vyos-r1` and `vyos-r2` IPs, loopbacks, floating static return routes (AD 200), SSH, and SSH public key over serial console, writes `ci`'s NAT DHCP address to `~/rf-lab/ci_ip.txt`, installs the lab SSH keypair onto `ci`, and copies `~/rf-lab/.env` to `ci:/home/netops/rf-lab/.env` (mode `600`).

6. **Verify SSH reachability:**
   ```bash
   CI_IP="$(cat ~/rf-lab/ci_ip.txt)"
   ssh "netops@${CI_IP}" "hostname && ip -brief addr"
   ssh "netops@${CI_IP}" "ssh -o StrictHostKeyChecking=no vyos@10.20.0.1 '/opt/vyatta/bin/vyatta-op-cmd-wrapper show version | head -n 3'"
   ssh "netops@${CI_IP}" "ssh -o StrictHostKeyChecking=no netops@10.12.0.2 'hostname && sudo vtysh -c \"show version\" | head -n 2'"
   ssh "netops@${CI_IP}" "ssh -o StrictHostKeyChecking=no vyos@10.23.0.2 '/opt/vyatta/bin/vyatta-op-cmd-wrapper show version | head -n 3'"
   ssh "netops@${CI_IP}" "ssh -o StrictHostKeyChecking=no netops@10.20.0.10 'hostname && ip -brief addr'"
   ```
