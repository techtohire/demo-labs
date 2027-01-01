# PAN-OS 12.2.4 OpenConfig gNMI telemetry lab

This is the GNS3 lab for the live demo. The firewall runs PAN-OS 12.2.4 and OpenConfig plugin 2.1.6. Its gNMI server listens on the management interface at TCP 9339. The monitor uses gnmic Subscribe to export real firewall counters to Prometheus and Grafana.

## Real GNS3 templates and links

| Node | Existing template | Role |
| --- | --- | --- |
| PA-VM-12.2.4 | `palo_alto_vm_12.2.4` (`PA-VM-KVM-12.2.4.qcow2`) | Firewall and router |
| Client | `AG-Zeek-Lab-Host` (`ag-zeek-lab-host:latest`) | iperf3 source endpoint |
| Server | `AG-Zeek-Lab-Host` (`ag-zeek-lab-host:latest`) | iperf3 sink endpoint |
| Monitor | `AG-Zeek-Lab-Host` (`ag-zeek-lab-host:latest`) | gnmic, Prometheus, Grafana |
| Mgmt-Switch | GNS3 Ethernet switch | Management segment |
| NAT | GNS3 NAT | Temporary package access |

The Palo Alto node needs **16 GB RAM, four vCPUs, and `-cpu host`**. These settings apply to the demo node. The Linux nodes act only as endpoints or monitoring services. The firewall routes between Client and Server.

| Link | Addressing |
| --- | --- |
| Client eth0 ↔ PA e1 (`ethernet1/1`) | 10.77.10.10/24, gateway 10.77.10.1 |
| PA e2 (`ethernet1/2`) ↔ Server eth0 | 10.77.20.1/24, 10.77.20.20/24, server gateway 10.77.20.1 |
| PA e0 (management) ↔ Mgmt-Switch e2 | 192.168.122.232/24 in the recorded lab |
| Monitor eth0 ↔ Mgmt-Switch e0 | 192.168.122.72/24 in the recorded lab |
| Mgmt-Switch e1 ↔ NAT nat0 | 192.168.122.0/24 |

The diagram is in [diagram.svg](diagram.svg) and [diagram.png](diagram.png). DHCP leases on a rebuilt lab may differ.

## Licensed inputs

Supply your own PAN-OS 12.2.4 image and OpenConfig 2.1.6 plugin. Neither vendor file is in this repository. The firewall's Device > Plugins page showed built-in 2.1.5 downloaded but uninstalled. The web upload of the 2.1.6 package failed with `Upload file size exceeded system limit`; the working import was PAN-OS's native `scp import plugin` command from the monitor's temporary SSH service. Device > Plugins then reported that 2.1.6 installed successfully.

PAN-OS forced a password change on the first admin login. Keep that password outside this folder, use a hidden prompt, and commit the change before rebooting. The first uncommitted password change reverted after reboot during preflight.

## Firewall configuration

Run the verified commands in [firewall-cli.txt](firewall-cli.txt) on the real PAN-OS console. Commit after configuring the interfaces, virtual router, zones, and allow rule. The rule is scoped to the two lab endpoints. The fault and restore commands at the end require a commit each.

## Monitor pipeline

Install `gnmic`, Prometheus, and Grafana on the Monitor endpoint. Keep gNMI credentials in a private file outside this published folder. [gnmic-output.yml](gnmic-output.yml) exposes Subscribe updates at port 9804. [prometheus.yml](prometheus.yml) scrapes that endpoint every five seconds. The Grafana files provision the Prometheus data source and the dashboard. Copy them to the monitor's Grafana provisioning directories and dashboard directory.

The dashboard uses `in-pkts` on `ethernet1/1` and `out-pkts` on `ethernet1/2`, then applies Prometheus `rate(...[1m])`. These leaves moved with real iperf3 traffic and stopped when traffic ended. In this preflight, gNMI Get returned byte counters, but Subscribe to the data-port octet leaves returned zero. Packet counters were verified under load and are the published graph source.

The plugin also returned `UP` and `DOWN` on an on-change subscription to `/interfaces/interface[name=ethernet1/1]/state/oper-status`, and successive five-second samples from `/system/state/current-datetime`. A broad Get of `/system/state` failed plugin validation; the individual system leaves worked.

## Reproduce the checks

Use a private gnmic config containing your own username, password, and TLS trust setting. The recorded lab used the firewall's self-signed management certificate. Run the commands in [monitor-commands.txt](monitor-commands.txt) at the monitor's real shell. Start the iperf3 server on Server and the client on Client. All metrics and graph points come from the firewall's gNMI stream.
