# Streaming telemetry with live traffic graphs

Follow real packets through two [Linux](https://github.com/torvalds/linux) routers into [gnmic](https://github.com/openconfig/gnmic), [Prometheus](https://github.com/prometheus/prometheus) and [Grafana](https://github.com/grafana/grafana).

## Topology

```text
client             monitored              transit               server
10.73.1.10 ---- edge       core ------ core       edge ---- 10.73.3.10
             10.73.1.2  10.73.2.2   10.73.2.3  10.73.3.2

management 10.73.0.0/24
monitored:57400 → gnmic:9804 → prometheus:9090 → grafana:3000
```

Each data link is a /24 veth pair. The client and server have only their data link and loopback. The iperf3 sender and curl share the client network namespace. The receiver and nginx share the server namespace. The arrows represent data flow. gnmic initiates the subscription, Prometheus pulls from gnmic, and Grafana queries Prometheus.

Both routers use Linux IP forwarding and the read-only Go service in router.go. It reads kernel interface statistics and operstate under /sys/class/net inside each router. It implements a teaching subset of openconfig-interfaces over [gNMI](https://github.com/openconfig/gnmi). Supported operations include Capabilities, Get and STREAM with SAMPLE using PROTO, absolute paths and a common interval of at least one second. Use edge, core or * as the interface name. Leaves include oper-status and the in/out pairs for octets, pkts, errors and discards. Linux counts all packets, including non-unicast traffic. Offloading can affect packet counts. This service omits Set, ON_CHANGE, authentication and TLS. Keep it isolated.

## Prerequisites

Use Linux or Ubuntu on WSL2 with a local rootful Docker Engine, Compose v2.36 or newer, iproute2, nsenter, sudo, curl and optionally jq. Run commands from this directory on an executable filesystem. The scripts need access to the same Linux kernel as the Docker daemon. Root privileges let nsenter configure the four lab namespaces. Internet access is needed for public images and Go modules.

Check that project name gnmi-graf-demo, the four listed subnets and loopback ports 19804, 19094 and 13094 are free. Grafana uses stock lab defaults and anonymous Viewer access. Keep all published ports on loopback.

```sh
docker ps -a
docker network ls
docker volume ls
docker images
ss -lnt
docker compose version
docker compose config --services
```

## Build and verify forwarding

```sh
sh build.sh
docker compose up -d monitored transit client server web receiver sender http
sudo sh links.sh
docker compose exec monitored ip route
docker compose exec transit ip route
docker compose exec client ping -c 4 10.73.3.10
docker compose exec client traceroute -n -m 4 10.73.3.10
```

Run links.sh once per fresh topology. The route to the server network goes through 10.73.2.3. Return traffic uses 10.73.2.2. Expect replies with TTL 62. If a node is recreated, tear down this project and rebuild its links.

## Inspect the gNMI stream

```sh
docker compose up -d gnmic
docker compose logs --tail 12 gnmic
oc() { docker compose exec -T gnmic /app/gnmic -a monitored:57400 --insecure -e proto "$@"; }
oc capabilities
oc get --path '/interfaces/interface[name=edge]/state/counters/in-octets'
oc subscribe --path '/interfaces/interface[name=edge]/state/oper-status' --mode stream --stream-mode sample --sample-interval 2s
```

Stop the foreground subscription with Ctrl+C. The configured collector keeps running. Compare actual totals before and after a ping.

```sh
curl -fsS http://127.0.0.1:19804/metrics | grep '^interfaces.*in_octets'
docker compose exec client ping -c 5 10.73.3.10
sleep 3
curl -fsS http://127.0.0.1:19804/metrics | grep '^interfaces.*in_octets'
```

Look for source="monitored" and interface_name="edge" or "core". The edge input total should increase. A string state is exported as an oper_status label on a sample with value 1.

## Open the monitoring stack

```sh
docker compose up -d prometheus
docker compose up -d grafana
```

1. Open [Status → Target health](http://127.0.0.1:19094/targets). Expect one gnmic endpoint UP. This confirms the HTTP scrape. Check device metrics separately.
2. Open the [expression browser](http://127.0.0.1:19094/query). Execute each expression separately. Choose Graph with a two-minute range and execute again during traffic.
3. Open the [provisioned dashboard](http://127.0.0.1:13094/d/gnmilive/streaming-telemetry?from=now-2m&to=now&refresh=5s). Allow at least 12 seconds to establish rates. Traffic should be near zero and both links UP. The internal data source URL is http://prometheus:9090.

```promql
up{job="gnmic"}
rate(interfaces_interface_state_counters_in_octets{interface_name="edge"}[12s]) * 8
rate(interfaces_interface_state_counters_out_octets{interface_name="core"}[12s]) * 8
rate(interfaces_interface_state_counters_in_pkts{interface_name="edge"}[12s])
irate(interfaces_interface_state_counters_in_octets{interface_name="edge"}[30s]) * 8
increase(interfaces_interface_state_counters_in_errors[5m])
increase(interfaces_interface_state_counters_out_discards[5m])
interfaces_interface_state_oper_status
resets(interfaces_interface_state_counters_in_octets{interface_name="edge"}[2m])
```

Prometheus can show a naming notice because gnmic preserves the leaf names without a _total suffix. These counters are cumulative kernel statistics. rate averages the per-second increase, irate uses the latest pair, and increase estimates the total over the window. Multiply octets per second by eight for bits per second. Never apply rate to state. The dashboard maps UP to 1 and other observed states to 0. Old status labels can persist until the five-second exporter expiration. The router and Prometheus sample every two seconds. Grafana refreshes every five seconds.

## Drive the graphs

Run one test at a time. Allow at least 15 seconds after each run for the rate to decay.

```sh
sh traffic.sh tcp 60
sh traffic.sh udp 24
sh traffic.sh http
sh traffic.sh ping 32
```

TCP aims for 40 Mbit/s. UDP aims for 18 Mbit/s and reports receiver loss and jitter. HTTP downloads three 12 MiB objects with pauses. Watch edge OUT for responses. The 12-second average can merge nearby bursts. Rapid ping sends small packets to the lab server for a bounded duration. Compare packet rate and bandwidth. Interface rates can differ from sender reports with headers, offload and sample boundaries.

## Investigate failures

Run `sh traffic.sh udp 75`. In a second terminal run the following. Watch edge turn DOWN while core stays UP. Restore the link even if the traffic test ends early.

```sh
docker compose exec monitored ip link set edge down
sleep 22
docker compose exec monitored ip link set edge up
docker compose exec client ping -c 3 10.73.3.10
```

Stop the collector while leaving the routers up. Inspect Target health and query up during the pause. Expect a scrape error and zero. Allow time for reconnection and a fresh scrape after restarting.

```sh
docker compose stop gnmic
sleep 25
docker compose start gnmic
```

For a real reset, transfer traffic and wait for a scrape. Run `sudo sh reset-edge.sh` once with generators stopped. This deletes only the client veth pair and recreates its addresses and default route. Wait six seconds, send more traffic and compare the raw counter, resets and rate. A decrease on the same series counts as a reset. Increments between the last scrape and reset are unknowable.

## Troubleshooting

- No ping → check routes, forwarding and interface state before querying telemetry.
- No updates → compare gnmic.yml with a Get. Check the interface key, leaf and encoding.
- Missing metric → inspect the endpoint and collector logs. Start with the name and then add labels. Avoid high-churn labels.
- Target DOWN → read the error. Check the port and management network.
- Empty panel → check data source UID labprom, time range and refresh. Use a window spanning multiple scrapes. Check clocks and collector gaps.

## Cleanup

Run `docker compose down -v --timeout 2`, then remove the generated router executable. The veth pairs vanish with their namespaces. Compare the original inventories. If gnmic was absent beforehand and is no longer needed, use `docker image rm ghcr.io/openconfig/gnmic:0.42.1`. Apply the same inventory check to other downloaded images. Preserve shared images and unrelated projects.
