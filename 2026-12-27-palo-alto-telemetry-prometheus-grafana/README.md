# Palo Alto firewall telemetry with Linux, Prometheus and Grafana

## Verified scope

On a fresh linked PA-VM running PAN-OS 11.0.2, the installed list initially contained VM-Series 4.0.2 and DLP 4.0.1. TCP 443 accepted connections. TCP 9339 timed out. The device accepted an upload of the official package, then Device → Plugins reported the following installation error.

> Installation of openconfig-2.1.6 failed: Minimum software version 12.1.0 required

The installed check mark stayed empty. TCP 9339 still timed out. No gNMI stream was established. This lab uses the PAN-OS operational XML API over HTTPS. The package and vendor images are excluded. The minimum above is specific to this package. It does not describe every OpenConfig release.

The two Alpine guests installed curl and iperf3 through the firewall. The client fetched RFC 9110 over HTTPS and the one-minute TCP test delivered 5.01 Mbit/s to the receiver. The session table identified iperf between trust and server. UDP delivered 2.00 Mbit/s with zero of 10,359 datagrams lost. All 250 echo requests received replies. The detailed web session log showed the original trust source, the translated outside address and the outbound policy. Commit 3 succeeded on the disposable firewall. The XML exporter used a pinned lab certificate with hostname matching disabled for that run. The published exporter validates both the chain and hostname.

The native test host could not initialize uBridge links reliably. An isolated Ethernet relay joined each guest to its firewall port, and a container-local TAP provided an upstream gateway, DNS and a separate management path. The portable topology script uses ordinary GNS3 links and NAT nodes. It requires a functional bridge backend and a collector that can reach the management network. Verify the topology and routes on your own backend before starting traffic.

**Using an existing firewall?** Skip the GNS3 launcher. Verify your interface names, management reachability and API permissions, then proceed to Monitoring. Adjust PORTS in exporter.py and the queries if your lab uses different ports.

## Paths and prerequisites

```text
Alpine     10.74.10.10 → trust e1/2 10.74.10.1 ┐
                                             PA-VM → e1/1 untrust → NAT → Internet
Alpine     10.74.30.10 ← server e1/3 10.74.30.1 ┘
Grafana → Prometheus → Python exporter → PA management HTTPS
```

Use isolated /24 lab networks. The example NAT gateway is 10.74.20.2 and the outside interface is 10.74.20.10. Substitute addresses for your own NAT segment. The management NIC uses DHCP. The two NAT nodes may share an upstream segment. Keep that segment private and restrict management to your workstation and collector. The server is routed separately so iperf does not traverse the internet or the outside NAT rule.

Supply your own licensed images, a GNS3 v2 server, a working uBridge installation, and a local gns3_mcp_server.py exposing the Python functions used in topology.py. Check the template names in the script. All QEMU templates require linked disks and WHPX. The two CML Alpine 3.23.3 linked clones use 512 MiB each. The launcher disables in-kernel interrupt delivery on those clones while retaining WHPX. Allow another 8 GiB for the firewall plus host overhead. Install Docker Compose v2 and Python 3.12.

## Bring up the devices

1. Set GNS3_MCP_DIR to the local MCP server directory. In its Python environment run `python -B topology.py`. The terminal owns this temporary project. It prints the UUID and console assignments and cleans up on normal exit or an exception. Keep it open.
2. On the firewall, set a unique lab login privately. Check `show system info`, `show interface management`, `show interface all` and `show plugins installed`. Compare MACs with the guest NIC order. Expect adapter 0 management, 1 outside, 2 inside and 3 server. Verify each before applying configuration. On 11.0.2 the bare `show plugins` command is incomplete. Run `request plugins check` and then `show plugins packages`. Check Device → Plugins for installed and available packages. From the collector test `Test-NetConnection $env:PAN_HOST -Port 9339` and compare with port 443. A blocked port alone cannot establish plugin absence.
3. The [OpenConfig installation guide](https://docs.paloaltonetworks.com/openconfig/2-0/openconfig-admin/getting-started/install-the-openconfig-plugin) documents automatic installation of plugin 2.0.1 or later starting at 11.0.4. For a compatible release use your own authorized package in Device → Plugins → Upload and select Install. Check the installation job and Installed column. On supported builds verify TLS and capabilities with [gNMIc](https://gnmic.openconfig.net/). This lab's exporter uses HTTPS XML API polling. It does not implement gNMI.
4. Review panos.txt on a clean clone. Remove conflicting virtual-wire bindings, default policies and zone memberships in the candidate configuration before assigning Layer 3 ports. Replace the outside address and next hop with unused values on your NAT network. Apply the commands in order. Wait for the commit job to finish with FIN and OK. Inspect Network → Interfaces and Virtual Routers, Policies → Security and NAT. Check `show routing route` and `ping host example.org`. The broad outbound rules are for a disposable lab only.
5. On the Alpine server verify the interface name with `ip link`. Run as root on a fresh guest with no existing default route.

```sh
ip link set eth0 up
ip addr add 10.74.30.10/24 dev eth0
ip route add default via 10.74.30.1
echo 'nameserver 10.74.20.2' > /etc/resolv.conf
wget -O /dev/null https://example.org/
apk add iperf3 busybox-extras
mkdir -p /tmp/www
dd if=/dev/zero of=/tmp/www/sample.bin bs=1M count=8
httpd -p 80 -h /tmp/www
iperf3 -s
```

6. On the Alpine client, connect only eth0 to the trust interface. Start with a fresh guest and check that no DHCP client is installing another route. Run each line separately.

```sh
ip link set eth0 up
ip addr add 10.74.10.10/24 dev eth0
ip route add default via 10.74.10.1
echo 'nameserver 10.74.20.2' > /etc/resolv.conf
ip route
ping -c 3 10.74.10.1
nslookup www.rfc-editor.org
apk add iperf3 curl
iperf3 --version
curl -I https://example.org/
```

Use your actual upstream resolver in both guests. If the image lacks package sources, enable the official Alpine main and community repositories for the installed release. Copy traffic.sh to the client or type the individual [iperf3](https://software.es.net/iperf/) and curl tests from the script in the guest.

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

## Reading the measurements

A zone groups interfaces that share a security policy. For a new connection the firewall routes the packet, checks the zone pair and records session state so replies can follow the session. An allow rule grants access. Dynamic IP and port translation separately maps the private source to an outside address and port. The server zone needs no translation because it can route back through the firewall.

Each scrape triggers fresh HTTPS operational queries. A gNMI STREAM subscription lets the target send updates over a persistent TLS connection on TCP 9339. OpenConfig defines models for data such as interfaces and components. Check the device capabilities and model-specific subscription support before collecting paths. The [vendor support table](https://docs.paloaltonetworks.com/openconfig/2-0/openconfig-admin/getting-started/pan-os-openconfig-model-support) covers paths such as `/interfaces`, `/components`, `/bgp` and the PAN-OS logging and reporting extensions. A successful package upload alone does not enable streaming. An increasing byte counter measures accumulated traffic. Prometheus `rate()` estimates its per-second change over a window and accounts for resets. Multiplying by eight converts bytes per second to bits per second. Active sessions are a gauge, so graph that sample directly. Grafana sends PromQL time-range queries to Prometheus and draws one series per label set. A missing series warrants investigation before calling it zero traffic.

## Traffic and interpretation

Observe 60 seconds of idle data. Run `sh traffic.sh tcp` on the client. Repeat with `udp`, `ping`, `public` and `http` one at a time. An extra `reverse` option is provided for comparison. Wait at least 45 seconds between runs. Compare trust RX with server TX during uploads and trust TX with server RX during reverse traffic. UDP targets 2 Mbit/s. Ping should use little bandwidth. The public test downloads an RFC. The HTTP test downloads the server file. Compare the 30-second rate window with the iperf interval. Avoid summing both ends of a forwarded flow.

During traffic use `show session all filter source 10.74.10.10` and verify the matched rule, egress interface and translated address. Filter Monitor → Traffic by `(addr.src in 10.74.10.10)` after closing the flow. Compare server and internet destinations.

## Troubleshooting and cleanup

On a failed scrape check `docker compose logs exporter`, DNS, certificate trust, API permissions and query duration. Compare the actual [operational response](https://pan.dev/panos/docs/panos-upgrade-assurance/api/firewall_proxy/) with exporter.py. Adjust field paths to the installed version. Missing optional counters are omitted. Required operation failures produce HTTP 503. Management CPU and memory do not measure dataplane utilization. Increase the five-second interval and four-second timeout together if needed, keeping timeout below interval. For production, size retention to disk capacity and alert on persistent scrape failures, sustained drops and expected links down.

Stop iperf with Ctrl+C. In the same shell verify the project name and run `docker compose down --volumes`. Remove temporary key files and revoke the lab key. Press Enter in the topology terminal and verify the UUID is gone. If the launcher was forcibly killed, verify the exact project name and UUID against its startup output before manually removing only that project.
