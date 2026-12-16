# Pinned Topology Versions & Upstream Artifact Checksums

All lab VM images, container appliances, and baked OS packages are pinned to exact observed builds. No upstream images or repositories are vendored in this workspace.

## Hypervisor & GNS3 Runtime (Inside `demo-lab`)

| Component | Exact Observed Version |
| :--- | :--- |
| Guest Host OS (`demo-lab`) | Ubuntu 24.04.1 LTS (`Linux 7.0.0-44-generic x86_64`, KVM VT-x) |
| GNS3 Server | `2.2.63` |
| Docker Engine | `29.10.1` (`build c48360f`) |
| `cloud-image-utils` | `0.33-1` (with `genisoimage 9:1.1.11-3.5`) |

## Network Device, Host & Sensor Base Images

### 1. VyOS Rolling Nightly (`vyos-r1`, `vyos-r2`)

- **Upstream Release Tag**: `2026.12.15-0019-rolling`
- **ISO Filename**: `vyos-2026.12.15-0019-rolling-generic-amd64.iso` (`653,262,848` bytes)
- **Download URL**: `https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.15-0019-rolling/vyos-2026.12.15-0019-rolling-generic-amd64.iso`
- **ISO SHA-256**: `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750`
- **Kernel**: `Linux 6.18.68-1-vyos`
- **Installed GNS3 Base Disk**: `~/GNS3/images/QEMU/vyos-rolling-2026.12.15-0019-rolling.qcow2` (4 GiB qcow2, serial console default, SSH port 22 enabled)

### 2. Official Ubuntu 24.04 LTS Cloud Image (`sensor`, `frr-core`, `wkstn1`, `wkstn2`, `c2srv`)

- **Upstream Release**: `release-20261213` (Ubuntu 24.04 LTS Noble Numbat)
- **Filename**: `ubuntu-24.04-server-cloudimg-amd64.img` (`607,870,464` bytes)
- **Download URL**: `https://cloud-images.ubuntu.com/releases/24.04/release-20261213/ubuntu-24.04-server-cloudimg-amd64.img`
- **SHA-256SUMS URL**: `https://cloud-images.ubuntu.com/releases/24.04/release-20261213/SHA256SUMS`
- **Image SHA-256**: `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2`
- **Kernel**: `Linux 6.8.0-155-generic`

#### Derived GNS3 Base Disks & Exact Baked Package Versions

| Base Image (`~/GNS3/images/QEMU/`) | Size | Used By | Exact Baked Apt Packages |
| :--- | :---: | :--- | :--- |
| `ubuntu-24.04-sensor-20261213.qcow2` | 20G | `sensor` | Clean cloud image; Zeek, Docker, RITA v5, ClickHouse installed live via `nat0` (see `sensor/versions_sensor.md`) |
| `ubuntu-24.04-frr-20261213.qcow2` | 6G | `frr-core` | `frr=8.4.4-1.1ubuntu6.8`, `frr-pythontools=8.4.4-1.1ubuntu6.8`, `traceroute=1:2.1.5-1` |
| `ubuntu-24.04-host-20261213.qcow2` | 6G | `wkstn1`, `wkstn2` | `curl=8.5.0-2ubuntu10.16`, `bind9-dnsutils=1:9.18.39-0ubuntu0.24.04.9`, `python3=3.12.3-0ubuntu2.1`, `python3-requests=2.31.0+dfsg-1ubuntu1.2` |
| `ubuntu-24.04-c2srv-20261213.qcow2` | 6G | `c2srv` | `nginx=1.24.0-2ubuntu7.23`, `dnsmasq=2.91-0ubuntu0.24.04.2`, `curl=8.5.0-2ubuntu10.16` |

### 3. Open vSwitch GNS3 Appliance (`ovs-br1`)

- **Docker Image**: `gns3/openvswitch:latest`
- **Upstream Link**: `https://hub.docker.com/r/gns3/openvswitch`
- **Exact Repo Digest**: `gns3/openvswitch@sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d`
- **GNS3 Node Adapters**: `8` (`eth0`–`eth7`)
- **OVS Bridge / Mirror**: Bridge `br0`, mirror `zeek-span` (`select-src-port=[eth1,eth2]`, `select-dst-port=[eth1,eth2]`, `output-port=eth4`)
