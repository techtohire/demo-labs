# VXLAN Packet Dissection Lab (Static Kernel VXLAN — No EVPN)

Companion hands-on lab for **VXLAN and EVPN Fundamentals: Overlays, VTEPs, VNIs, and the BGP Control Plane**.

This lab is intentionally **not** a second BGP EVPN fabric. It builds a minimal two-container **static Linux kernel VXLAN tunnel** (flood-and-learn with a static head-end replication entry for BUM traffic) over a private Docker bridge network so you can capture encapsulated VXLAN frames on the underlay and dissect every header byte by byte against **RFC 7348**.

## Topology

```text
  +-----------------------------------+       +-----------------------------------+
  |              vtep1                |       |              vtep2                |
  |                                   |       |                                   |
  |  Overlay:  vxlan10100             |       |  Overlay:  vxlan10100             |
  |    IP:     10.100.0.11/24         |       |    IP:     10.100.0.12/24         |
  |    MAC:    02:00:00:00:01:11      |       |    MAC:    02:00:00:00:01:12      |
  |    VNI:    10100  UDP dst: 4789   |       |    VNI:    10100  UDP dst: 4789   |
  |               |                   |       |               |                   |
  |               v (encap/decap)     |       |               v (encap/decap)     |
  |  Underlay: eth0                   |       |  Underlay: eth0                   |
  |    IP:     172.30.10.11/24        |       |    IP:     172.30.10.12/24        |
  +-----------------|-----------------+       +-----------------|-----------------+
                    |                                           |
                    +--------- vxlan_underlay (172.30.10.0/24) -+
                               Docker private bridge (no host ports)
```

## Safety by Default

- **Zero published host ports:** `docker-compose.yml` defines no `ports:` mappings.
- **Private RFC 1918 addressing only:** Underlay `172.30.10.0/24`, overlay `10.100.0.0/24`.
- **No credentials, tokens, or cloud resources:** Everything runs locally inside Docker.

## Quick Start

1. Build and start the containers and configure the static VXLAN tunnel (idempotent — safe to re-run):
   ```bash
   ./setup.sh
   ```

2. Verify the VXLAN interface and flood-and-learn Forwarding Database (FDB) on `vtep1`:
   ```bash
   docker compose exec vtep1 ip -d link show vxlan10100
   docker compose exec vtep1 bridge fdb show dev vxlan10100
   ```
   Before sending overlay traffic, `bridge fdb show dev vxlan10100` contains only the static BUM head-end replication entry (`00:00:00:00:00:00 dst 172.30.10.12`).

3. Ping across the VXLAN overlay from `vtep1` to `vtep2`:
   ```bash
   docker compose exec vtep1 ping -c 4 10.100.0.12
   ```

4. Re-check the FDB on `vtep1` to observe **data-plane MAC learning**:
   ```bash
   docker compose exec vtep1 bridge fdb show dev vxlan10100
   ```
   You should now see `02:00:00:00:01:12 dst 172.30.10.12` learned dynamically from incoming encapsulated frames.

## Capture Exercise (Underlay Dissection)

Open two terminals in this `lab/` folder.

### Terminal 1 — Capture Encapsulated VXLAN Frames on the Underlay (`eth0`)

Using `tcpdump` (verbose header decode + link-layer MACs + write `.pcap`):
```bash
docker compose exec vtep1 tcpdump -i eth0 -nn -vv -e -w /tmp/my-vxlan.pcap "udp port 4789"
```

Or capture live with `tshark` (full RFC 7348 VXLAN + inner frame dissection):
```bash
docker compose exec vtep1 tshark -i eth0 -f "udp port 4789" -V -c 4
```

### Terminal 2 — Generate Overlay Traffic

Flush the ARP cache on `vtep1` so you capture both the broadcast **ARP Request** (BUM traffic) and the unicast **ICMP Echo Request / Reply**, then ping `vtep2`:
```bash
docker compose exec vtep1 ip neigh flush dev vxlan10100
docker compose exec vtep1 ping -c 3 10.100.0.12
```

### Inspect the Saved Capture

Decode with `tcpdump`:
```bash
docker compose exec vtep1 tcpdump -r /tmp/my-vxlan.pcap -nn -vv -e
```

Extract exact outer + VXLAN + inner fields with `tshark`:
```bash
docker compose exec vtep1 tshark -r /tmp/my-vxlan.pcap -T fields \
  -E header=y -E separator='|' \
  -e frame.number -e frame.len \
  -e ip.src -e ip.dst \
  -e udp.srcport -e udp.dstport \
  -e vxlan.flags -e vxlan.vni
```

Compare total wire length (`frame.len`) against the inner ICMP packet length (`84` bytes IP + `14` bytes inner Ethernet = `98` bytes inner Ethernet frame + `50` bytes VXLAN/UDP/IPv4/Outer-Eth = `148` bytes on the underlay wire).

## Header Dissection Worksheet

Run the capture exercise above, pick **one encapsulated ICMP Echo Request frame** sent from `vtep1` to `vtep2`, and fill in each field directly from your `tcpdump` / `tshark` output:

| Layer / Header | Field | RFC 7348 Reference | Your Observed Value |
|---|---|---|---|
| **Outer Ethernet** (14 B) | Source MAC (`eth.src`) | §5 Outer Ethernet | |
| **Outer Ethernet** (14 B) | Destination MAC (`eth.dst`) | §5 Outer Ethernet | |
| **Outer IPv4** (20 B) | Source IP (`ip.src`) | §5 Outer IP (ingress VTEP) | |
| **Outer IPv4** (20 B) | Destination IP (`ip.dst`) | §5 Outer IP (egress VTEP) | |
| **Outer UDP** (8 B) | Source Port (`udp.srcport`) | §5 Flow-hash entropy (49152–65535 rec.) | |
| **Outer UDP** (8 B) | Destination Port (`udp.dstport`) | §5 IANA well-known port `4789` | |
| **VXLAN Header** (8 B) | Flags (`vxlan.flags`) | §5 `I`-bit set (`0x08` / `00001000`) | |
| **VXLAN Header** (8 B) | VNI (`vxlan.vni`) | §5 24-bit VXLAN Network Identifier | |
| **Inner Ethernet** (14 B) | Inner Source MAC | §5 Original L2 frame | |
| **Inner Ethernet** (14 B) | Inner Destination MAC | §5 Original L2 frame | |
| **Inner IPv4** (20 B) | Inner Source IP | Original L3 payload | |
| **Inner IPv4** (20 B) | Inner Destination IP | Original L3 payload | |
| **Overhead Check** | Outer wire length minus inner Ethernet frame length | 14 + 20 + 8 + 8 = 50 bytes | |

### Bonus Observation Questions

1. What is the **Inner Destination MAC** on the very first encapsulated frame after flushing `ip neigh`? Why did `vtep1` know which underlay IP to send that broadcast frame to?
2. Look at `udp.srcport` on the ICMP Echo Request vs. the ARP Request. Does the Linux kernel keep the same UDP source port or hash it per flow?
3. What changes in `bridge fdb show dev vxlan10100` before and after the first ping?

## Automated Verification

Run the included test suite to verify idempotent setup, VNI `10100` and UDP destination port `4789`, overlay connectivity, data-plane FDB learning, and live underlay `tcpdump`/`tshark` capture:

```bash
./tests/run-tests.sh
```

## Tear Down

```bash
docker compose down -v
```
