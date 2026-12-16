# Pinned Topology Versions & Upstream Artifact Checksums

All lab VM images, container appliances, and baked OS packages are pinned to exact observed builds. No upstream images or repositories are vendored in this workspace.

## Hypervisor & GNS3 Runtime (Inside `demo-lab`)

| Component | Exact Observed Version |
| :--- | :--- |
| Guest Host OS (`demo-lab`) | Ubuntu 24.04.5 LTS (`Linux 7.0.0-44-generic x86_64`, KVM VT-x) |
| GNS3 Server | `2.2.63` |
| Docker Engine | `29.10.1` |
| `cloud-image-utils` | `0.33-1` (with `genisoimage 9:1.1.11-3.5`) |
| `python3-pexpect` | `4.9-2` |
| `python3-requests` | `2.31.0+dfsg-1ubuntu1.2` |

## Network Device, Host & CI Base Images

### 1. VyOS Rolling Nightly (`vyos-r1`, `vyos-r2`)

- **Upstream Release Tag**: `2026.12.15-0019-rolling` (Built `Tue 15 Dec 2026 00:20 UTC`, `x86_64`, `generic`)
- **ISO Filename**: `vyos-2026.12.15-0019-rolling-generic-amd64.iso` (`653,262,848` bytes)
- **Download URL**: `https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.15-0019-rolling/vyos-2026.12.15-0019-rolling-generic-amd64.iso`
- **ISO SHA-256**: `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750`
- **Kernel**: `Linux 6.18.68-1-vyos`
- **Installed GNS3 Base Disk**: `~/GNS3/images/QEMU/vyos-rolling-2026.12.15-0019-rolling.qcow2` (4 GiB qcow2, serial console default, SSH port 22 enabled)

### 2. Official Ubuntu 24.04 LTS Cloud Image (`ci`, `frr-core`, `client1`)

- **Upstream Release**: `release-20261213` (Ubuntu 24.04 LTS Noble Numbat)
- **Filename**: `ubuntu-24.04-server-cloudimg-amd64.img` (`607,870,464` bytes)
- **Download URL**: `https://cloud-images.ubuntu.com/releases/24.04/release-20261213/ubuntu-24.04-server-cloudimg-amd64.img`
- **SHA-256SUMS URL**: `https://cloud-images.ubuntu.com/releases/24.04/release-20261213/SHA256SUMS`
- **Image SHA-256**: `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2`
- **Kernel**: `Linux 6.8.0-155-generic`

#### Derived GNS3 Base Disks & Exact Baked Package Versions

| Base Image (`~/GNS3/images/QEMU/`) | Size | Used By | Exact Baked Apt Packages |
| :--- | :---: | :--- | :--- |
| `ubuntu-24.04-ci-20261213.qcow2` | 12G | `ci` | `git=1:2.43.0-1ubuntu7.5`, `python3=3.12.3-0ubuntu2.1`, `python3-pip=24.0+dfsg-1ubuntu1.3`, `python3-venv=3.12.3-0ubuntu2.1`, `python3-paramiko=2.12.0-2ubuntu4.1`, `python3-requests=2.31.0+dfsg-1ubuntu1.2`, `python3-yaml=6.0.1-2build2`, `curl=8.5.0-2ubuntu10.16`, `jq=1.7.1-3ubuntu0.24.04.3`, `openssh-client=1:9.6p1-3ubuntu13.20`, `rsyslog=8.2312.0-3ubuntu9.7` |
| `ubuntu-24.04-frr-20261213.qcow2` | 6G | `frr-core` | `frr=8.4.4-1.1ubuntu6.8`, `frr-pythontools=8.4.4-1.1ubuntu6.8`, `traceroute=1:2.1.5-1` |
| `ubuntu-24.04-host-20261213.qcow2` | 6G | `client1` | `curl=8.5.0-2ubuntu10.16`, `bind9-dnsutils=1:9.18.39-0ubuntu0.24.04.9`, `traceroute=1:2.1.5-1`, `python3=3.12.3-0ubuntu2.1`, `python3-requests=2.31.0+dfsg-1ubuntu1.2` |

### 3. Open vSwitch GNS3 Appliance (`ovs-br1`)

- **Docker Image**: `gns3/openvswitch:latest`
- **Upstream Link**: `https://hub.docker.com/r/gns3/openvswitch`
- **Exact Repo Digest**: `gns3/openvswitch@sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d`
- **GNS3 Node Adapters**: `8` (`eth0`–`eth7`)
- **OVS Bridge**: `br0` (`datapath_type: netdev`, L2 switching `vyos-r1 eth0`, `client1 eth0`, `ci eth1`)

## Observed Live GNS3 Project State (`opa-conftest-qwen`)

- **Project ID**: `2f7ada62-72f2-4165-b638-45af90e348df`
- **`ci` NAT DHCP Address**: `192.168.122.66` (written to `~/opa-lab/ci_ip.txt`)
- **Guest RAM Usage with all 8 nodes running (including zero-RAM `far-sw1`)**: `5.6 GiB` used / `10 GiB` available (out of `15 GiB` guest RAM, `0 B` swap)
