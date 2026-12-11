# ntopng Web GUI Hands-On Lab (Ubuntu 24.04 LTS Loopback VM)

Reusable local hands-on lab for installing the official open-source **ntopng Community Edition** on an isolated Ubuntu 24.04 LTS virtual machine, binding the web GUI strictly to loopback (`127.0.0.1:3000`), connecting over a loopback SSH tunnel, and exploring live RFC 5737 traffic across the Dashboard, Interfaces, Flows, and Hosts views.

## Cost and Safety Notice

- **Zero cloud spend:** Runs locally on an isolated Ubuntu 24.04 LTS virtual machine with the free open-source Community Edition (`--community=`). No paid license or cloud resources are used.
- **Loopback-only listener:** `/etc/ntopng/ntopng.conf` binds HTTP strictly to `127.0.0.1:3000` and disables the default wildcard HTTPS listener (`--https-port=0`). Do not expose ntopng to a public network in this lab.
- **Safe test traffic:** Uses an isolated virtual Ethernet pair (`veth-lab0`) and Linux network namespace (`labns`) with RFC 5737 documentation subnets (`198.51.100.0/24` local, `203.0.113.0/24` and `192.0.2.53` remote). No production network is tapped.

## Files in This Lab

| File | Purpose |
| --- | --- |
| `install.sh` | Installs prerequisites, adds the official ntop stable APT repository for Ubuntu 24.04, installs `ntopng` and `redis-server`, creates the isolated `veth-lab0`/`labns` RFC 5737 pair, writes `/etc/ntopng/ntopng.conf`, and starts both services. |
| `lab_traffic_gen.py` | Generates safe local RFC 5737 HTTP, DNS, SSH-banner, and ICMP flows across `veth-lab0`. |
| `verify.sh` | Runs 9 automated checks covering `redis-server`, `ntopng`, `--community=`, loopback-only socket binding, absence of wildcard `0.0.0.0:3000`/`3001` listeners, HTTP reachability, and `veth-lab0` interface state. |
| `cleanup.sh` | Stops the traffic generator, `ntopng`, and `redis-server`, removes `veth-lab0` and `labns`, and leaves installed packages and VM files intact. |
| `sample.env` | Sample environment variable defaults (copy to `.env` if customizing). |

## Quick Start

1. Copy the lab scripts to your isolated Ubuntu 24.04 LTS VM and run the installer:
   ```bash
   sudo bash install.sh
   ```
2. Verify service health and loopback-only binding:
   ```bash
   sudo bash verify.sh
   ```
3. Start the isolated RFC 5737 traffic generator:
   ```bash
   sudo nohup ip netns exec labns python3 lab_traffic_gen.py --mode server >/tmp/lab_srv.log 2>&1 &
   sudo nohup python3 lab_traffic_gen.py --mode client >/tmp/lab_cli.log 2>&1 &
   ```
4. From your workstation, open a loopback SSH tunnel (using local port `13000` to avoid conflicts with port `3000`):
   ```bash
   ssh -N -L 127.0.0.1:13000:127.0.0.1:3000 <user>@<vm-ip>
   ```
5. Open `http://127.0.0.1:13000` in your browser (sign in with default `admin` / `admin` and change the password immediately when prompted).
6. When finished, stop lab services cleanly without deleting VM files:
   ```bash
   sudo bash cleanup.sh
   ```

## Observed Verification Results

- **OS:** Ubuntu 24.04.5 LTS
- **Packages installed:** `ntopng` `7.0.261201-30262`, `ntopng-data` `7.0.261201`, `ndpi` `6.0.0-6218`, `redis-server` `5:7.0.15`
- **Socket check:** `LISTEN 127.0.0.1:3000` only (no wildcard `0.0.0.0:3000` or `0.0.0.0:3001` listener)
- **`verify.sh` result:** `9 passed, 0 failed`

## Official Documentation References

- [What is ntopng](https://www.ntop.org/guides/ntopng/what_is_ntopng.html)
- [Installation](https://www.ntop.org/guides/ntopng/installation.html)
- [How to Start ntopng](https://www.ntop.org/guides/ntopng/how_to_start/)
- [The ntopng Configuration File](https://www.ntop.org/guides/ntopng/how_to_start/configuration_file.html)
- [Running ntopng as a Daemon](https://www.ntop.org/guides/ntopng/how_to_start/running_as_a_daemon.html)
- [User Interface Guide](https://www.ntop.org/guides/ntopng/user_interface/)
- [Traffic Dashboard](https://www.ntop.org/guides/ntopng/user_interface/network_interface/dashboard/dashboard.html)
- [Flows](https://www.ntop.org/guides/ntopng/user_interface/network_interface/flows/flows.html)
- [Hosts](https://www.ntop.org/guides/ntopng/user_interface/network_interface/hosts/hosts.html)
- [Available Versions and Licensing](https://www.ntop.org/guides/ntopng/versions_and_licensing.html)
