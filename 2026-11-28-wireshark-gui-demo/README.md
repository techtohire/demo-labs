# Wireshark Graphical Interface Demo Lab (`2026-11-28-wireshark-gui-demo`)

A self-contained, local Linux lab that recreates the Wireshark graphical interface walkthrough using two isolated Linux network namespaces and RFC 5737 documentation addresses (`198.51.100.0/24`). Zero cloud resources, zero external traffic, and zero secrets.

## Requirements

- Ubuntu 24.04 (or any modern Linux distribution with `iproute2`, `python3`, and a graphical display)
- Official Wireshark package (`wireshark` and `tshark`)

## 1. Install Wireshark (Ubuntu 24.04)

```bash
sudo apt-get update
sudo apt-get install -y wireshark tshark
sudo usermod -aG wireshark "$USER"
# Log out and back in (or run: newgrp wireshark) so group membership takes effect
wireshark --version
```

Tested with **Wireshark 4.2.2 (`4.2.2-1.1build3`)** on Ubuntu 24.04.3 LTS.

## 2. Start the Isolated Lab Network

`setup_lab.sh` creates two isolated Linux network namespaces connected by a virtual Ethernet (`veth`) pair:

- Client namespace `ws-demo-cli`: interface `ws-lab0` (`198.51.100.20/24`)
- Server namespace `ws-demo-srv`: interface `ws-lab-srv` (`198.51.100.10/24`), running `lab_server.py` (UDP/53 DNS + TCP/80 HTTP)

```bash
chmod +x setup_lab.sh teardown_lab.sh lab_server.py generate_traffic.py
./setup_lab.sh
```

Verify the interfaces:

```bash
sudo ip netns exec ws-demo-cli ip -br addr show ws-lab0
sudo ip netns exec ws-demo-srv ip -br addr show ws-lab-srv
```

## 3. Launch Wireshark and Capture Live Traffic

Start Wireshark inside the client namespace so only `ws-lab0` and loopback appear in the capture list:

```bash
sudo ip netns exec ws-demo-cli sudo -u "$USER" env DISPLAY="$DISPLAY" wireshark &
```

1. On the Welcome screen, select `ws-lab0` (optionally check **Capture -> Options** / `Ctrl+K` to review promiscuous mode and the Capture Filter box) and start a live capture.
2. In a second terminal, generate the repeatable 46-packet exchange (ARP, 2 ICMP pings, 2 DNS queries, and 3 HTTP requests):

```bash
sudo ip netns exec ws-demo-cli python3 ./generate_traffic.py
```

3. Stop the capture (`Ctrl+E`).

## 4. Observed Traffic Summary (46 Packets)

| Frames | Protocol | Exchange |
|---|---|---|
| 1–2 | ARP | `Who has 198.51.100.10? Tell 198.51.100.20` and reply |
| 3–6 | ICMP | 2 Echo (ping) request/reply pairs |
| 7–8 | DNS | `portal.lab.internal` -> `A 198.51.100.10` |
| 9–10 | DNS | `unknown.lab.internal` -> `No such name` (NXDOMAIN) |
| 11–22 | TCP / HTTP | Stream 0: `GET /status HTTP/1.1` -> `HTTP/1.0 200 OK` (`application/json`) |
| 23–34 | TCP / HTTP | Stream 1: `GET /health HTTP/1.1` -> `HTTP/1.0 200 OK` (`text/plain`) |
| 35–46 | TCP / HTTP | Stream 2: `GET /missing HTTP/1.1` -> `HTTP/1.0 404 Not Found` (`text/plain`) |

## 5. Display Filters Used in the Demo

| Display Filter | Expected Matches | Purpose |
|---|---|---|
| `dns` | 4 packets | Show only DNS queries and responses |
| `tcp.port == 80` | 36 packets | Show all TCP handshakes, HTTP payloads, ACKs, and FIN teardowns on port 80 |
| `http` | 6 packets | Show only application-layer HTTP requests and responses |
| `dns \|\| http` | 10 packets | Correlate DNS name resolution with subsequent HTTP requests |
| `http.response.code == 200` | 2 packets | Built via right-click **Apply as Filter -> Selected** |
| `tcp.stream eq 0` | 12 packets | Automatically applied by **Analyze -> Follow -> TCP Stream** on `GET /status` |

## 6. GUI Features Walked Through

- **Help -> About Wireshark** — verify version and build details
- **Three Panes** — Packet List, Packet Details, and synchronized Packet Bytes (hex + ASCII)
- **Coloring Rules** — visual triage in the Packet List (`View -> Coloring Rules`)
- **Analyze -> Follow -> TCP Stream** (`Ctrl+Alt+Shift+T`) — reconstruct client (red) and server (blue) payloads
- **Statistics -> Conversations** and **Statistics -> Endpoints** — summarize traffic pairs and top talkers across Ethernet, IPv4, TCP, and UDP
- **File -> Export Specified Packets** — save only displayed packets (`tcp.stream eq 0`, 12 packets) to `http_status_stream.pcapng` (included in this folder as a sample export)

## 7. Teardown

Stop the lab server and remove both network namespaces and the `veth` pair:

```bash
./teardown_lab.sh
```

## Official Documentation

- Wireshark User's Guide: https://www.wireshark.org/docs/wsug_html_chunked/
- Wireshark Display Filter Reference: https://www.wireshark.org/docs/dfref/
