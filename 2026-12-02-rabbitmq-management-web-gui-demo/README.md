# RabbitMQ Management Web GUI — Loopback Ubuntu 24.04 LTS Lab

A safe-by-default, zero-cloud-spend local lab for installing Community RabbitMQ on an isolated Ubuntu 24.04 LTS virtual machine, enabling the official `rabbitmq_management` plugin, binding both AMQP and Management HTTP listeners strictly to loopback (`127.0.0.1`), and touring the Management Web GUI over an SSH loopback tunnel.

## Cost and Safety Warning

- **Zero cloud spend:** Everything runs locally on an isolated Ubuntu 24.04 LTS virtual machine.
- **Loopback-only binding:** Both `listeners.tcp.default = 127.0.0.1:5672` and `management.tcp.ip = 127.0.0.1` keep AMQP and the Management HTTP UI off any public or LAN interface.
- **Default `guest` user:** Per the official RabbitMQ Access Control documentation, the default `guest` user (`guest` / `guest`) is restricted to `localhost` connections via `loopback_users`. In shared or production environments, create a dedicated user with a strong generated password and delete or update `guest`.
- **Safe CLI defaults:** Every optional create-resource step in `cli-walkthrough.sh` defaults to `EXECUTE=0` (read-only dry-run).

## Observed Lab Versions

- **Operating System:** Ubuntu 24.04.5 LTS (`amd64`, kernel `6.8.0-147-generic`)
- **Erlang/OTP:** `29.1.3` (from Team RabbitMQ official Ubuntu Noble apt repository)
- **RabbitMQ Server:** `4.4.1` (from Team RabbitMQ official Ubuntu Noble apt repository)
- **Enabled Plugins:** `rabbitmq_management`, `rabbitmq_management_agent`, `rabbitmq_web_dispatch`

## Lab Files

- `install.sh` — Adds Team RabbitMQ's official signing key and Ubuntu 24.04 (Noble) apt repositories, installs Erlang/OTP and `rabbitmq-server`, writes loopback-only `/etc/rabbitmq/rabbitmq.conf`, and enables `rabbitmq_management`.
- `verify.sh` — Confirms `rabbitmq-server` is active, `rabbitmq_management` is enabled, `127.0.0.1:15672` and `127.0.0.1:5672` are listening, no wildcard (`0.0.0.0` or `[::]`) Management or AMQP listeners exist, and `http://127.0.0.1:15672/` returns HTTP 200.
- `cli-walkthrough.sh` — Runs read-only `rabbitmqctl`, `rabbitmq-plugins`, and `rabbitmq-diagnostics` inspection commands; optional resource creation is gated behind `EXECUTE=1`.
- `cleanup.sh` — Stops `rabbitmq-server` cleanly without deleting the virtual machine or its files.
- `sample.env` — Template environment variables (uses RFC 5737 sample IP `192.0.2.10`; copy to `.env` locally and never commit `.env`).
- `.gitignore` — Excludes `.env`, SSH keys, state files, logs, and virtual machine disk images.

## Quick Start

1. Provision an isolated Ubuntu 24.04 LTS (`amd64`) virtual machine on your local hypervisor.
2. Copy the lab scripts to the virtual machine and run the installer:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh cli-walkthrough.sh
   ./install.sh
   ```
3. Verify loopback-only listeners and plugin activation:
   ```bash
   ./verify.sh
   ```
4. From your workstation, open a loopback SSH tunnel (replace `192.0.2.10` with your local VM's private IP):
   ```bash
   ssh -N -L 127.0.0.1:15672:127.0.0.1:15672 labadmin@192.0.2.10
   ```
5. Open `http://127.0.0.1:15672/` in your browser and sign in as localhost to explore **Overview**, **Connections**, **Channels**, **Exchanges**, **Queues and Streams**, and **Admin -> Virtual Hosts**.
6. Run the read-only CLI inspection (default `EXECUTE=0`):
   ```bash
   ./cli-walkthrough.sh
   ```
   To optionally create the `netops-lab` virtual host via CLI:
   ```bash
   EXECUTE=1 ./cli-walkthrough.sh
   ```
7. When finished, stop the RabbitMQ service cleanly without deleting the VM:
   ```bash
   ./cleanup.sh
   ```

## Official RabbitMQ Documentation References

- Management Plugin: https://www.rabbitmq.com/docs/management
- Management Command Line (`rabbitmqadmin`): https://www.rabbitmq.com/docs/management-cli
- Installing on Debian and Ubuntu: https://www.rabbitmq.com/docs/install-debian
- Plugins: https://www.rabbitmq.com/docs/plugins
- Monitoring: https://www.rabbitmq.com/docs/monitoring
- Connections: https://www.rabbitmq.com/docs/connections
- Channels: https://www.rabbitmq.com/docs/channels
- Exchanges: https://www.rabbitmq.com/docs/exchanges
- Queues: https://www.rabbitmq.com/docs/queues
- Virtual Hosts: https://www.rabbitmq.com/docs/vhosts
- Access Control: https://www.rabbitmq.com/docs/access-control
- Networking: https://www.rabbitmq.com/docs/networking
- Configuration: https://www.rabbitmq.com/docs/configure
- Command Line Tools: https://www.rabbitmq.com/docs/cli
- `rabbitmq-plugins(8)`: https://www.rabbitmq.com/docs/man/rabbitmq-plugins.8
- `rabbitmqctl(8)`: https://www.rabbitmq.com/docs/man/rabbitmqctl.8
- Definitions: https://www.rabbitmq.com/docs/definitions
