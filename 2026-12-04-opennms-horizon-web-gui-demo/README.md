# OpenNMS Horizon Web GUI Hands-On Lab (Ubuntu 24.04 LTS)

Safe, self-hosted lab for deploying **official OpenNMS Horizon** (`36.0.6-1`) on an isolated Ubuntu 24.04 LTS virtual machine with:

- **Loopback-only Web UI**: Jetty bound strictly to `127.0.0.1:8980` (`org.opennms.netmgt.jetty.host = 127.0.0.1`), backed by UFW denying `8980/tcp` on `eth0`, and accessed over an encrypted SSH loopback tunnel (`ssh -L 127.0.0.1:8980:127.0.0.1:8980`).
- **Isolated Lab-Only Discovery Scope**: Linux bridge `br-lab` (`10.77.0.1/24`, `net.ipv4.ip_forward=0`) with four isolated Linux network namespaces (`lab-core-01` `10.77.0.11`, `lab-dist-01` `10.77.0.12`, `lab-edge-01` `10.77.0.13`, `lab-app-01` `10.77.0.14`) running `snmpd` and lightweight HTTP servers. Discovery is restricted strictly to `10.77.0.11` through `10.77.0.14` plus `127.0.0.1` self-monitoring.

## Requirements

Per the official OpenNMS Horizon system requirements:
- Isolated Ubuntu 24.04 LTS (64-bit) VM — recommended at least 4 vCPU, 6 GB static RAM, 50 GB disk.
- Required runtime components installed by `install.sh`: OpenJDK 21, PostgreSQL, `rrdtool`, `jrrd2`, and official `opennms` packages from `https://debian.opennms.org`.

## Files

- `install.sh` — Creates `br-lab` and the four lab namespaces, adds the official OpenNMS GPG key and apt repository, installs `opennms`, `jrrd2`, and `rrdtool`, configures PostgreSQL using a mode-600 secret file (`/root/.opennms-lab/db.env`), initializes the schema (`/opt/opennms/bin/install -dis`), binds Jetty to `127.0.0.1:8980`, configures UFW, and restricts discovery to `10.77.0.11`–`10.77.0.14`.
- `verify.sh` — Confirms official packages, loopback-only `127.0.0.1:8980` listener, HTTP 200 on loopback, active UFW rules, disabled IPv4 forwarding, and lab-only discovery range.
- `cleanup.sh` — Stops `opennms`, stops lab namespace processes, removes all four lab namespaces, and deletes `br-lab` without deleting the VM.
- `sample-config/` — Redacted reference configs (`01-loopback-ui.properties`, `discovery-configuration.xml`, `snmp-config.xml`).

## Quick Start

1. Copy `install.sh`, `verify.sh`, and `cleanup.sh` into your isolated Ubuntu 24.04 LTS VM.
2. Run the install:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ./install.sh
   ```
3. Verify isolation and loopback binding:
   ```bash
   ./verify.sh
   ```
4. Open an encrypted loopback SSH tunnel from your workstation:
   ```bash
   ssh -N -L 127.0.0.1:8980:127.0.0.1:8980 <user>@<vm-ip>
   ```
5. Browse to `http://127.0.0.1:8980/opennms/login.jsp`, change the default `admin` password on first sign-in, and explore the Dashboard, Discovery configuration, Inventory, Node details, Outages, Alarms, Events, Resource Graphs, and Notification settings.
6. Test a live outage and recovery inside the VM:
   ```bash
   sudo ip netns exec lab-edge-01 ip link set vn-edge-01 down
   # Observe Outages, Alarms, and Events in the web UI, then restore:
   sudo ip netns exec lab-edge-01 ip link set vn-edge-01 up
   ```
7. Clean up inside the VM, then stop the VM from your hypervisor without deleting it:
   ```bash
   ./cleanup.sh
   ```

## Observed Notes (Horizon 36.0.6 on Ubuntu 24.04 LTS)

- Horizon 36 installs under `/opt/opennms` (with `/etc/opennms` symlinked to `/opt/opennms/etc`), so `runjava -s`, `fix-permissions`, and `install -dis` live in `/opt/opennms/bin/`.
- Horizon 36 defaults to `MultithreadedJniRrdStrategy`, which requires installing `jrrd2` and `rrdtool` alongside `opennms`.
- In `discovery-configuration.xml`, Horizon 36 XSD validation rejects the deprecated `threads` attribute and requires `<specific>` elements before `<include-range>`.

## Official Sources

- https://www.opennms.com/
- https://www.opennms.com/horizon/
- https://docs.opennms.com/
- https://docs.opennms.com/horizon/latest/
- https://github.com/OpenNMS/opennms
- https://docs.opennms.com/horizon/latest/deployment/architecture/introduction.html
- https://docs.opennms.com/horizon/latest/deployment/core/introduction.html
- https://docs.opennms.com/horizon/latest/deployment/core/system-requirements.html
- https://docs.opennms.com/horizon/latest/deployment/core/install.html
- https://docs.opennms.com/horizon/latest/deployment/core/debian/install-core.html
- https://docs.opennms.com/horizon/latest/deployment/core/containers.html
- https://docs.opennms.com/horizon/latest/reference/configuration/core-docker.html
- https://docs.opennms.com/horizon/latest/operation/quick-start/introduction.html
- https://docs.opennms.com/horizon/latest/operation/quick-start/users.html
- https://docs.opennms.com/horizon/latest/operation/quick-start/inventory.html
- https://docs.opennms.com/horizon/latest/operation/quick-start/service-assurance.html
- https://docs.opennms.com/horizon/latest/operation/quick-start/performance-data.html
- https://docs.opennms.com/horizon/latest/operation/quick-start/notifications.html

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| OpenNMS/opennms | https://github.com/OpenNMS/opennms | `b4b8f305fa078bce99ebc7a1d675efaaba2ddbe5` | **not copied** (about 450 MB, over the 300 MB limit); clone it from the source URL at that commit: `git clone https://github.com/OpenNMS/opennms.git && git -C opennms checkout b4b8f305fa078bce99ebc7a1d675efaaba2ddbe5` |
