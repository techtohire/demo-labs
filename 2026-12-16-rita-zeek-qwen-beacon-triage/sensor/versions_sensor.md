# Sensor Component Pinned Versions & Digests

Recorded live on `sensor` (`Ubuntu 24.04`, `Python 3.12.3`) on `2026-12-16`.

## Core Packages & Releases

| Component | Upstream Source | Pinned Version / Tag | SHA-256 / Repo Digest |
|---|---|---|---|
| Zeek | https://download.opensuse.org/repositories/security:/zeek/xUbuntu_24.04/ | `zeek=9.0.2-0` (`zeek-core=9.0.2-0`, `zeekctl=9.0.2-0`, `zeek-client=9.0.2-0`) | Signed by official OBS `security:zeek` GPG key |
| RITA v5 release tarball | https://github.com/activecm/rita/releases/tag/v5.1.2 (`rita-v5.1.2.tar.gz`) | `v5.1.2` | `c77d99842877439dac5b460b4b17d081f21e32eab40263dfade32ccc81afaec0` |
| RITA container image | `ghcr.io/activecm/rita:v5.1.2` | `v5.1.2` | `sha256:a2bb0ef6185e33780dbc3ce7d86e38ac7a65c98e729e17510fe29717eb34b76a` |
| ClickHouse container image | `clickhouse/clickhouse-server:24.1.6` | `24.1.6` | `sha256:01e7e0649effc174327c73582e7b4ed05499f71ba67e4ce0bc1e97b465844024` |
| syslog-ng container image | `lscr.io/linuxserver/syslog-ng:latest` | `latest` (pinned by digest) | `sha256:45107833d3b07c9356da3619609e97ff13c86c87e96144f0c6d07ef3a6212437` |
| Docker Engine (`docker-ce`) | https://download.docker.com/linux/ubuntu (`noble`) | `5:29.10.2-1~ubuntu.24.04~noble` (`docker-ce-cli=5:29.10.2-1~ubuntu.24.04~noble`) | Signed by official Docker APT GPG key |
| Docker Compose plugin | https://download.docker.com/linux/ubuntu (`noble`) | `5.8.1-1~ubuntu.24.04~noble` | Signed by official Docker APT GPG key |
| `containerd.io` | https://download.docker.com/linux/ubuntu (`noble`) | `2.4.3-1~ubuntu.24.04~noble` | Signed by official Docker APT GPG key |
| `docker-buildx-plugin` | https://download.docker.com/linux/ubuntu (`noble`) | `0.39.1-1~ubuntu.24.04~noble` | Signed by official Docker APT GPG key |

## Python Virtual Environment (`sensor:~/rita-lab/.venv`, Python 3.12.3)

Direct pins (`sensor/requirements.txt`):
- `requests==2.32.3`
- `netmiko==4.5.0`
- `python-dotenv==1.0.1`
- `rich==13.9.4`
- `pydantic==2.10.6`

Full observed `pip freeze`:
```text
annotated-types==0.8.0
bcrypt==5.1.0
certifi==2026.11.20
cffi==2.1.1
charset-normalizer==3.5.3
cryptography==51.0.1
idna==3.22
invoke==3.0.3
markdown-it-py==4.3.0
mdurl==0.1.2
netmiko==4.5.0
ntc_templates==9.4.1
paramiko==5.1.0
pycparser==3.12
pydantic==2.10.6
pydantic_core==2.27.2
Pygments==2.21.0
PyNaCl==1.6.2
pyserial==3.5
python-dotenv==1.0.1
PyYAML==6.0.5
requests==2.32.3
rich==13.9.4
ruamel.yaml==0.19.1
scp==0.16.2
textfsm==2.1.2
typing_extensions==4.16.0
urllib3==2.8.1
```

## Sensor Resource Footprint (4 GB VM, 20 GB Disk)

- RAM observed with Zeek `9.0.2` + ClickHouse `24.1.6` + `syslog-ng` running: `920 MiB` used / `3.8 GiB` total (`2.9 GiB` available, `0B` swap).
- ClickHouse query memory cap (`/etc/rita/config.xml`): `max_memory_usage=1500000000` (1.5 GB), `max_bytes_before_external_group_by=750000000` (750 MB).
- Disk observed: `4.6 GiB` used / `19 GiB` total (`25%`).
