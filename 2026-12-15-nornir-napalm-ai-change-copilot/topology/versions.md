# Pinned Versions & Upstream Artifact Checksums

All lab images, container appliances, and Python packages are pinned to exact observed builds. No upstream images or repositories are vendored in this workspace.

## Hypervisor & GNS3 Runtime (Inside `demo-lab`)

| Component | Exact Version |
| :--- | :--- |
| Guest Host OS (`demo-lab`) | Ubuntu 24.04.1 LTS (`Linux 7.0.0-44-generic x86_64`, KVM VT-x) |
| GNS3 Server | `2.2.63` |
| Docker Engine | `29.10.1` (`build c48360f`) |
| `cloud-image-utils` | `0.33-1` (with `genisoimage 9:1.1.11-3.5`) |

## Network Device & Control Node Images

### 1. VyOS Rolling Nightly (`vyos-r1`, `vyos-r2`)

- **Upstream Release Tag**: `2026.12.15-0019-rolling`
- **Published**: `2026-12-15T02:43:43Z` (`Built on: Tue 15 Dec 2026 00:20 UTC`, Build UUID `fa5c0618-f8d8-427f-8386-cd83f39a4531`)
- **ISO Filename**: `vyos-2026.12.15-0019-rolling-generic-amd64.iso` (`653,262,848` bytes)
- **Download URL**: `https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.15-0019-rolling/vyos-2026.12.15-0019-rolling-generic-amd64.iso`
- **ISO SHA-256**: `a3f29f4559ec2a443f370cacefa5d0037534b2af144013a1b0c63ac6c5d76750`
- **Installed GNS3 Base Disk**: `~/GNS3/images/QEMU/vyos-rolling-2026.12.15-0019-rolling.qcow2` (4 GiB virtual disk, serial console default, SSH port 22 enabled)

### 2. Official Ubuntu 24.04 LTS Cloud Image (`ctrl`, `frr-r3`, `frr-r4`)

- **Upstream Release**: `release-20261213` (Ubuntu 24.04 LTS Noble Numbat)
- **Filename**: `ubuntu-24.04-server-cloudimg-amd64.img` (`607,870,464` bytes)
- **Download URL**: `https://cloud-images.ubuntu.com/releases/24.04/release-20261213/ubuntu-24.04-server-cloudimg-amd64.img`
- **SHA-256SUMS URL**: `https://cloud-images.ubuntu.com/releases/24.04/release-20261213/SHA256SUMS`
- **Image SHA-256**: `ce8aacfc51dca2628edf87901336f21d0443bb9961d8523e727f33d76c2c77e2`
- **FRR Package (installed on `frr-r3` and `frr-r4`)**: `frr=8.4.4-1.1ubuntu6.8` (with `frr-pythontools=8.4.4-1.1ubuntu6.8`)
- **FRR Image Selection Note**: Existing `gp-lab-ubuntu-frr.qcow2` and `gp-lab-ubuntu-frr-r2.qcow2` in `~/GNS3/images/QEMU` were probed strictly read-only using a temporary copy-on-write overlay without modifying those files. Because their login credentials are unknown, those base images were left untouched and `frr-r3`/`frr-r4` were built cleanly from the verified official Ubuntu 24.04 cloud image (`release-20261213`) + cloud-init NoCloud seeds + official Ubuntu `apt install frr`.

### 3. Open vSwitch GNS3 Appliance (`ovs-sw1`)

- **Docker Image**: `gns3/openvswitch:latest`
- **Exact Repo Digest**: `gns3/openvswitch@sha256:e06fc817d0030753014aee0399ca229adfa56bbe477cc4081a5f42cbb003112d`
- **GNS3 Node Adapters**: `8` (`eth0`–`eth7`)

### 4. Local LLM Endpoint (Operator-Managed)

- **Model**: `qwen4-35b-a3b` (`unsloth/Qwen4-35B-A3B-GGUF`, quant `UD-IQ2_XS`, `llama.cpp` `llama-server`)
- **Configuration**: Loaded from `~/copilot-lab/.env` (mode `600`; URL and key never logged or committed). Verified HTTP `200` on `GET /v1/models` from `ctrl`.

## Control Node (`ctrl`) Python Environment (`~/copilot-lab/.venv`)

- **Python**: `3.12.3`
- **Direct Requirements Note**:
  - Latest `napalm-vyos` on PyPI is `0.2.1` (not `0.2.2`).
  - `setuptools==75.8.2` is pinned explicitly because `setuptools>=82` removed `pkg_resources`, which `napalm==5.0.0` imports on startup.

### Exact `pip freeze` from `ctrl:~/copilot-lab/.venv`

```text
annotated-types==0.8.0
bcrypt==5.1.0
certifi==2026.11.20
cffi==2.1.1
charset-normalizer==3.5.3
cryptography==51.0.1
idna==3.22
Jinja2==3.1.6
junos-eznc==2.8.3
lxml==6.2.1
markdown-it-py==4.3.0
MarkupSafe==3.0.4
mdurl==0.1.2
napalm==5.0.0
napalm-vyos==0.2.1
ncclient==0.7.2
netaddr==1.3.0
netmiko==4.5.0
netutils==1.19.3
nornir==3.5.0
nornir_napalm==0.5.0
ntc_templates==9.4.1
paramiko==3.5.1
pycparser==3.12
pydantic==2.14.4
pydantic_core==2.50.5
pyeapi==1.0.4
Pygments==2.21.0
PyNaCl==1.6.2
pyparsing==3.3.4
pyserial==3.5
python-dotenv==1.0.1
PyYAML==6.0.2
requests==2.32.3
rich==15.0.0
ruamel.yaml==0.19.1
scp==0.16.2
setuptools==75.8.2
six==1.17.0
textfsm==2.1.2
transitions==0.9.3
ttp==0.10.1
ttp_templates==0.6.24
typing-inspection==0.4.5
typing_extensions==4.16.0
urllib3==2.8.1
VyattaConfParser==0.5.5
yamlloader==1.6.0
```
