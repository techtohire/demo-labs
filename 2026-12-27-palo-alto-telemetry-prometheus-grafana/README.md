# Palo Alto firewall telemetry with Windows, Prometheus and Grafana

**Lab design, pending end-to-end validation.** Native Windows GNS3 2.2.63 rejected the Windows template's required virtual TPM. The installed Windows QEMU also lacked the Ubuntu machine type pc-q35-focal. Check compatibility before building. The Windows traffic tests have not been run.

## Verified scope

On a linked PA-VM 11.0.2 clone, the management and first three data MAC addresses matched adapters 0 through 3. The interface, zone, routing, logging and source NAT configuration committed. The management interface resolved a public hostname and received ping replies. A package refresh followed by `show plugins packages` and `show plugins installed` showed only VM-Series and DLP. HTTPS connected and TCP 9339 timed out from the same collector.

A temporary Ethernet relay connected the isolated collector to management. Prometheus scraped the XML API exporter every five seconds. Grafana's data source returned results for all eight panels. The firewall provided receive drops only. These were idle checks. They establish no client throughput, policy hits or NAT translations. The test used loopback within one network namespace and trusted the disposable appliance certificate directly. The portable Compose configuration below uses service names, a trusted CA and hostname verification.

**Using an existing firewall?** Skip the GNS3 launcher. Verify your interface names, management reachability and API permissions, then proceed to Monitoring. Adjust PORTS in exporter.py and the queries if your lab uses different ports.

## Paths and prerequisites

```text
Windows 11 10.74.10.10 → trust e1/2 10.74.10.1 ┐
                                             PA-VM → e1/1 untrust → NAT → Internet
Alpine     10.74.30.10 ← server e1/3 10.74.30.1 ┘
Grafana → Prometheus → Python exporter → PA management HTTPS
```

Use isolated /24 lab networks. The example NAT gateway is 10.74.20.2 and the outside interface is 10.74.20.10. Substitute addresses for your own NAT segment. The management NIC uses DHCP. The two NAT nodes may share an upstream segment. Keep that segment private and restrict management to your workstation and collector. The server is routed separately so iperf does not traverse the internet or the outside NAT rule.

Supply your own licensed images, a GNS3 v2 server, a working uBridge installation, and a local gns3_mcp_server.py exposing the Python functions used in topology.py. Check the four template names in the script. All QEMU templates require linked disks and WHPX. Windows needs UEFI, TPM, pc-q35-focal and Cascadelake-Server. **The supplied launcher cannot boot Windows on a backend without those features.** Use a compatible backend or adapt the topology to your platform first. Allow memory for two 8 GiB guests, Alpine and the host. Install Docker Compose v2 and Python 3.12.

## Bring up the devices

1. Set GNS3_MCP_DIR to the local MCP server directory. In its Python environment run `python -B topology.py`. The terminal owns this temporary project. It prints the UUID and console assignments and cleans up on normal exit or an exception. Keep it open.
2. On the firewall, set a unique lab login privately. Check `show system info`, `show interface management`, `show interface all` and `show plugins installed`. Compare MACs with the guest NIC order. Expect adapter 0 management, 1 outside, 2 inside and 3 server. Verify each before applying configuration. On 11.0.2 the bare `show plugins` command is incomplete. Run `request plugins check` and then `show plugins packages`. Check Device → Plugins for installed and available packages. From the collector test `Test-NetConnection $env:PAN_HOST -Port 9339` and compare with port 443. A blocked port alone cannot establish plugin absence.
3. The [OpenConfig installation guide](https://docs.paloaltonetworks.com/openconfig/2-0/openconfig-admin/getting-started/install-the-openconfig-plugin) documents automatic installation of plugin 2.0.1 or later starting at 11.0.4. On supported builds verify TLS and capabilities with [gNMIc](https://gnmic.openconfig.net/). This lab's exporter uses HTTPS XML API polling. It does not implement gNMI.
4. Review panos.txt on a clean clone. Remove conflicting virtual-wire bindings, default policies and zone memberships in the candidate configuration before assigning Layer 3 ports. Replace the outside address and next hop with unused values on your NAT network. Apply the commands in order. Wait for the commit job to finish with FIN and OK. Inspect Network → Interfaces and Virtual Routers, Policies → Security and NAT. Check `show routing route` and `ping host example.org`. The broad outbound rules are for a disposable lab only.
5. In Alpine verify the interface name with `ip link`. Run as root on a fresh guest with no existing default route.

```sh
ip link set eth0 up
ip addr add 10.74.30.10/24 dev eth0
ip route add default via 10.74.30.1
echo 'nameserver 1.1.1.1' > /etc/resolv.conf
wget -O /dev/null https://example.org/
apk add iperf3
mkdir -p /tmp/www
dd if=/dev/zero of=/tmp/www/sample.bin bs=1M count=8
busybox httpd -p 80 -h /tmp/www
iperf3 -s
```

6. Inside the Windows clone connect only the trust NIC. Set IPv4 to 10.74.10.10/24 with gateway 10.74.10.1 and resolver 1.1.1.1. Check `route print` for VPNs or more specific routes. Install a trusted Windows build of [iperf3](https://software.es.net/iperf/) on PATH and copy traffic.ps1 into the guest. Check `iperf3.exe --version` and run `.\traffic.ps1 Check`. Confirm the client source and security rule in Monitor → Traffic. The public download should show source translation and the local server connection should retain the client IP.

## Monitoring

Create a restricted operational API identity. Install a trusted management certificate with a matching DNS name. Set PAN_HOST to that name without a URL scheme, reachable from Docker. Set PAN_KEY_FILE, PAN_CA_FILE and GF_PASSWORD_FILE to absolute paths outside this repository holding the API key, PEM trust anchor and Grafana password. Keep them private. Check that loopback ports 19189, 19091 and 13091 are free. Pick a unique Compose project name and retain it for cleanup.

```sh
export COMPOSE_PROJECT_NAME=pa-telemetry-$(date +%s)
docker compose config --quiet
docker compose up -d
curl -fsS http://127.0.0.1:19189/metrics
```

On [Prometheus](https://prometheus.io/docs/introduction/overview/) at http://127.0.0.1:19091/targets inspect the panos job. Check Table first and Graph after several scrapes. Open [Grafana](https://grafana.com/docs/grafana/latest/) at http://127.0.0.1:13091 and select Palo Alto | XML API polling.

```promql
up{job="panos"}
rate(pan_rx_bytes_total{interface="ethernet1/2"}[30s]) * 8
rate(pan_tx_packets_total{interface="ethernet1/3"}[30s])
pan_sessions_active
pan_sessions_per_second
```

## Traffic and interpretation

Observe 60 seconds of idle data. In guest PowerShell run `.\traffic.ps1 TCP`, then Reverse, UDP, Ping and Download as separate tests. Wait at least 45 seconds between runs. Compare trust RX with server TX during uploads and trust TX with server RX during reverse traffic. UDP targets 5 Mbit/s. Ping should use little bandwidth. Download retrieves a public RFC before repeating local HTTP transfers. Compare the 30-second rate window with the iperf interval. Avoid summing both ends of a forwarded flow.

During traffic use `show session all filter source 10.74.10.10` and verify the matched rule, egress interface and translated address. Filter Monitor → Traffic by `(addr.src in 10.74.10.10)` after closing the flow. Compare server and internet destinations.

## Troubleshooting and cleanup

On a failed scrape check `docker compose logs exporter`, DNS, certificate trust, API permissions and query duration. Compare the actual [operational response](https://pan.dev/panos/docs/panos-upgrade-assurance/api/firewall_proxy/) with exporter.py. Adjust field paths to the installed version. Missing optional counters are omitted. Required operation failures produce HTTP 503. Management CPU and memory do not measure dataplane utilization. Increase the five-second interval and four-second timeout together if needed, keeping timeout below interval. For production, size retention to disk capacity and alert on persistent scrape failures, sustained drops and expected links down.

Stop iperf with Ctrl+C. In the same shell verify the project name and run `docker compose down --volumes`. Remove temporary key files and revoke the lab key. Press Enter in the topology terminal and verify the UUID is gone. If the launcher was forcibly killed, verify the exact project name and UUID against its startup output before manually removing only that project.
