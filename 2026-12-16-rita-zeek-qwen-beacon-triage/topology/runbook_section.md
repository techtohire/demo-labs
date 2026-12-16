## Lab Topology & Build Runbook

### Overview

The lab runs live inside the Ubuntu 24.04 Hyper-V VM (`demo-lab`) using GNS3 `2.2.63` with KVM hardware acceleration. Every router, switch, workstation, server, and sensor in the topology is real — no simulators or synthetic log generators are used:

- **`vyos-r1` & `vyos-r2`**: Official VyOS rolling nightly build (`2026.12.15-0019-rolling`), installed to a 4 GiB qcow2 base image with serial console and SSH enabled. `vyos-r1` enforces VyOS 1.5 `firewall ipv4 forward filter` containment rules.
- **`frr-core`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`) baked with official Ubuntu `frr` running OSPF Area 0 toward `vyos-r1` and eBGP AS `65001` toward `vyos-r2`.
- **`ovs-br1`**: Official Open vSwitch GNS3 Docker appliance (`gns3/openvswitch:latest`) switching the `10.20.0.0/24` branch LAN and mirroring `wkstn1` (`eth1`) + `wkstn2` (`eth2`) to `sensor eth2` (`eth4`).
- **`wkstn1` & `wkstn2`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`) hosts generating normal HTTP/DNS browsing plus the lab-only simulated beacon (`wkstn1`) and benign periodic control job (`wkstn2`).
- **`c2srv`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`) baked with `nginx` and `dnsmasq`, bound to three RFC 5737 addresses (`198.51.100.10`, `.20`, `.30`).
- **`sensor`**: Official Ubuntu 24.04 LTS cloud image (`release-20261213`, 2 vCPU, 4096 MB RAM, 20 GiB disk) with three NICs: `eth0` on GNS3 `nat0`, `eth1` on `10.20.0.50/24` management, and `eth2` as a promiscuous, IP-less Zeek SPAN interface.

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

4. **Build the Ubuntu 24.04 base qcow2 images (`sensor`, `frr-core`, `host`, `c2srv`):**
   ```bash
   ./topology/build_ubuntu_images.sh
   ```
   Downloads `ubuntu-24.04-server-cloudimg-amd64.img` (`release-20261213`), verifies SHA-256 `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2`, prepares the 20 GiB `sensor` image, and bakes `frr`, host utilities, and `nginx`+`dnsmasq` into 6 GiB base images.

5. **Create, wire, start, and bootstrap GNS3 project `rita-zeek-qwen`:**
   ```bash
   python3 ./topology/build_gns3.py
   ```
   - Ensures `gns3server` is running (reads credentials dynamically from `~/.config/GNS3/2.2/gns3_server.conf`).
   - Builds per-node cloud-init NoCloud seed ISOs injecting `demo-lab`'s `~/.ssh/id_ed25519.pub`.
   - Creates all 9 nodes with neat GUI coordinates, wires all 9 links, starts all nodes, bootstraps `vyos-r1` and `vyos-r2` IPs + SSH over serial console, and writes `sensor`'s NAT DHCP IP to `~/rita-lab/sensor_ip.txt`.

6. **Configure the real Open vSwitch SPAN mirror on `ovs-br1`:**
   ```bash
   ./topology/configure_ovs_mirror.sh
   ```
   Creates mirror `zeek-span` on `br0` mirroring `eth1` (`wkstn1`) and `eth2` (`wkstn2`) ingress+egress to `eth4` (`sensor eth2`).

7. **Copy `.env` (mode `600`) and lab SSH keypair onto `sensor`:**
   ```bash
   SENSOR_IP="$(cat ~/rita-lab/sensor_ip.txt)"
   scp ~/rita-lab/.env "netops@${SENSOR_IP}:~/rita-lab/.env"
   ssh "netops@${SENSOR_IP}" "chmod 600 ~/rita-lab/.env"
   scp ~/.ssh/id_ed25519 ~/.ssh/id_ed25519.pub "netops@${SENSOR_IP}:~/.ssh/"
   ssh "netops@${SENSOR_IP}" "chmod 600 ~/.ssh/id_ed25519 && chmod 644 ~/.ssh/id_ed25519.pub"
   ```
   Verify mirrored frames arrive on `sensor eth2` via `sudo tcpdump -i eth2 -n -c 4` while pinging `10.20.0.1` from `wkstn1`.
