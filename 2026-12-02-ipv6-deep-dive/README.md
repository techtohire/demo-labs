# IPv6 Deep Dive — Hands-On Docker Lab

This local Docker lab accompanies the **IPv6 Deep Dive: Addressing, SLAAC, DHCPv6, NDP, and Transition Mechanisms** class. It runs completely locally with **zero published host ports** (`docker exec` only), **no credentials**, and **RFC 3849 documentation prefixes (`2001:db8::/32`)** plus RFC 1918 / RFC 4193 lab-local Docker bridge networks.

## Topology & Pinned Images

| Container | Image (Pinned Tag) | Role | Link / IPv6 Addresses |
| :--- | :--- | :--- | :--- |
| `ipv6lab-r1` | `frrouting/frr:v8.4.1` | Dual-link IPv6 router sending RAs | Link A: `2001:db8:10:1::1/64`, `2001:db8:10:20::1/64`, `fe80::10:ff:fe00:1`<br>Link B: `2001:db8:10:2::1/64`, `fe80::10:ff:fe00:201` |
| `ipv6lab-kea6` | `docker.cloudsmith.io/isc/docker/kea-dhcp6:2.6.2` | ISC Kea DHCPv6 server (`IA_NA` + `IA_PD`) | Link A: `fe80::10:ff:fe00:6` (serves `2001:db8:10:20::100–::1ff` and `IA_PD 2001:db8:20::/56` as `/64`s) |
| `ipv6lab-h1` | `debian:12.8-slim` (built via `Dockerfile.host`) | Host 1 on Link A (SLAAC + DHCPv6 client) | Link A: `2001:db8:10:1:10:ff:fe00:11/64` (SLAAC), `fe80::10:ff:fe00:11` |
| `ipv6lab-h2` | `debian:12.8-slim` (built via `Dockerfile.host`) | Host 2 on Link A (SLAAC) | Link A: `2001:db8:10:1:10:ff:fe00:12/64` (SLAAC), `fe80::10:ff:fe00:12` |
| `ipv6lab-srv1` | `debian:12.8-slim` (built via `Dockerfile.host`) | Server on Link B (static) | Link B: `2001:db8:10:2::10/64`, `fe80::10:ff:fe00:210` |

> **Docker IPv6 note:** Docker bridge networks require an IPAM subnet when `enable_ipv6: true` is set (`fd00:10:1::/64` and `fd00:10:2::/64` are used solely as bootstrap networks). At startup, `r1`, `h1`, `h2`, and `srv1` flush the Docker bootstrap global addresses so that only the `2001:db8::/32` documentation prefixes and link-local `fe80::/64` addresses appear on the interfaces. All hosts use `addrgenmode eui64` with fixed lab MACs (`02:10:00:00:00:11`, `02:10:00:00:00:12`) so your observed SLAAC addresses match the exercises below deterministically.

## Start the Lab

```bash
docker compose up -d --build
```

Wait about 5–10 seconds for FRR `zebra` to send Router Advertisements and `kea6` to finish DAD and bind UDP port 547.

---

## Exercise 1: Observe the Router Advertisement and SLAAC Addresses

Inspect the Router Advertisement arriving from `r1` and check the SLAAC addresses formed on `h1` and `h2`:

```bash
docker exec ipv6lab-h1 rdisc6 -1 eth0
docker exec ipv6lab-h1 ip -6 addr show dev eth0
docker exec ipv6lab-h2 ip -6 addr show dev eth0
```

**Expected output (`rdisc6 -1 eth0` on `h1`):**

```text
Soliciting ff02::2 (ff02::2) on eth0...

Hop limit                 :           64 (      0x40)
Stateful address conf.    :          Yes
Stateful other conf.      :          Yes
Mobile home agent         :           No
Router preference         :       medium
Neighbor discovery proxy  :           No
Router lifetime           :           30 (0x0000001e) seconds
Reachable time            :  unspecified (0x00000000)
Retransmit time           :  unspecified (0x00000000)
 Prefix                   : 2001:db8:10:1::/64
  On-link                 :          Yes
  Autonomous address conf.:          Yes
  Valid time              :      2592000 (0x00278d00) seconds
  Pref. time              :       604800 (0x00093a80) seconds
 Prefix                   : 2001:db8:10:20::/64
  On-link                 :          Yes
  Autonomous address conf.:           No
  Valid time              :      2592000 (0x00278d00) seconds
  Pref. time              :       604800 (0x00093a80) seconds
 Source link-layer address: 02:10:00:00:00:01
 Recursive DNS server     : 2001:db8:10:2::10
  DNS server lifetime     :          600 (0x00000258) seconds
 from fe80::10:ff:fe00:1
```

**Expected output (`ip -6 addr show dev eth0` on `h1` and `h2`):**

```text
# h1
    inet6 2001:db8:10:1:10:ff:fe00:11/64 scope global dynamic mngtmpaddr proto kernel_ra
       valid_lft 2592000sec preferred_lft 604800sec
    inet6 fe80::10:ff:fe00:11/64 scope link proto kernel_ll
       valid_lft forever preferred_lft forever

# h2
    inet6 2001:db8:10:1:10:ff:fe00:12/64 scope global dynamic mngtmpaddr proto kernel_ra
       valid_lft 2592000sec preferred_lft 604800sec
    inet6 fe80::10:ff:fe00:12/64 scope link proto kernel_ll
       valid_lft forever preferred_lft forever
```

Notice that `2001:db8:10:1::/64` has **Autonomous (`A`) = Yes** so both hosts formed SLAAC addresses, while `2001:db8:10:20::/64` has **Autonomous (`A`) = No** so hosts do not SLAAC on the DHCPv6 pool prefix.

---

## Exercise 2: Neighbor Discovery and the Neighbor Cache Before & After `ping -6`

Flush the neighbor cache on `h1`, verify it is empty, capture ICMPv6 NDP frames in one shell (optional) while pinging `h2`, and check the neighbor cache again:

```bash
docker exec ipv6lab-h1 ip -6 neigh flush dev eth0
docker exec ipv6lab-h1 ip -6 neigh show dev eth0
docker exec ipv6lab-h1 ping -6 -c 2 2001:db8:10:1:10:ff:fe00:12
docker exec ipv6lab-h1 ip -6 neigh show dev eth0
```

To see the exact NDP frames on the wire before the ping, run `tcpdump` during the ping:

```bash
docker exec ipv6lab-h1 ip -6 neigh flush dev eth0
docker exec -d ipv6lab-h1 sh -c "tcpdump -ni eth0 -c 4 icmp6 > /tmp/ndp.txt 2>&1"
sleep 1
docker exec ipv6lab-h1 ping -6 -c 1 2001:db8:10:1:10:ff:fe00:12
sleep 1
docker exec ipv6lab-h1 cat /tmp/ndp.txt
```

**Expected output:**
- Before `ping -6`: `ip -6 neigh show dev eth0` prints no entry for `h2`.
- On the wire (`tcpdump`):
  ```text
  IP6 2001:db8:10:1:10:ff:fe00:11 > ff02::1:ff00:12: ICMP6, neighbor solicitation, who has 2001:db8:10:1:10:ff:fe00:12, length 32
  IP6 2001:db8:10:1:10:ff:fe00:12 > 2001:db8:10:1:10:ff:fe00:11: ICMP6, neighbor advertisement, tgt is 2001:db8:10:1:10:ff:fe00:12, length 32
  IP6 2001:db8:10:1:10:ff:fe00:11 > 2001:db8:10:1:10:ff:fe00:12: ICMP6, echo request, ...
  IP6 2001:db8:10:1:10:ff:fe00:12 > 2001:db8:10:1:10:ff:fe00:11: ICMP6, echo reply, ...
  ```
- After `ping -6`:
  ```text
  2001:db8:10:1:10:ff:fe00:12 lladdr 02:10:00:00:00:12 REACHABLE
  ```

The **NDP Neighbor Solicitation (ICMPv6 Type 135)** sent to `h2`'s solicited-node multicast address (`ff02::1:ff00:12`) and `h2`'s unicast **Neighbor Advertisement (ICMPv6 Type 136)** populated `h1`'s neighbor cache and moved the entry from `INCOMPLETE` to `REACHABLE`.

---

## Exercise 3: Acquire a Stateful DHCPv6 Lease (`IA_NA`) and Delegated Prefix (`IA_PD`)

Run `dhclient -6` on `h1` to request both a stateful address (`-N` for `IA_NA`) and a delegated prefix (`-P` for `IA_PD`) from `kea6`, then inspect both client and server state:

```bash
docker exec ipv6lab-h1 dhclient -6 -N -P -1 -v eth0
sleep 2
docker exec ipv6lab-h1 ip -6 addr show dev eth0
docker exec ipv6lab-h1 cat /var/lib/dhcp/dhclient6.leases
docker exec ipv6lab-kea6 cat /var/lib/kea/kea-leases6.csv
```

**Expected output (client exchange summary):**

```text
XMT: Solicit on eth0, interval 1010ms.
RCV: Advertise message on eth0 from fe80::10:ff:fe00:6.
RCV:  | | X-- IAADDR 2001:db8:10:20::100
RCV:  | | X-- IAPREFIX 2001:db8:20::/64
XMT: Request on eth0, interval 1070ms.
RCV: Reply message on eth0 from fe80::10:ff:fe00:6.
PRC: Bound to lease 00:01:00:01:...:02:10:00:00:00:06.
```

**Expected output (`ip -6 addr show dev eth0` on `h1` after DAD completes):**

```text
    inet6 2001:db8:10:20::100/128 scope global dynamic
       valid_lft 3971sec preferred_lft 2971sec
    inet6 2001:db8:10:1:10:ff:fe00:11/64 scope global dynamic mngtmpaddr
       valid_lft 2591997sec preferred_lft 604797sec
    inet6 fe80::10:ff:fe00:11/64 scope link
       valid_lft forever preferred_lft forever
```

**Expected output (`/var/lib/kea/kea-leases6.csv` on `kea6`):**

```text
address,duid,valid_lifetime,expire,subnet_id,pref_lifetime,lease_type,iaid,prefix_len,...
2001:db8:10:20::100,00:01:00:01:...,4000,...,1,3000,0,17,128,...
2001:db8:20::,00:01:00:01:...,4000,...,1,3000,2,17,64,...
```

Notice `lease_type=0` (`IA_NA`, `/128`) for `2001:db8:10:20::100` and `lease_type=2` (`IA_PD`, `/64`) for `2001:db8:20::/64`. (In a real router acting as a DHCPv6-PD requesting router, the delegated `/64` is then assigned to a downstream LAN interface.)

---

## Exercise 4: Ping the Link B Server (`srv1`) and Trace the Route

Verify the route `h1` selects toward `srv1` (`2001:db8:10:2::10`), ping `srv1` (both from the SLAAC address and optionally from the DHCPv6 lease), and run `traceroute -6`:

```bash
docker exec ipv6lab-h1 ip -6 route get 2001:db8:10:2::10
docker exec ipv6lab-h1 ping -6 -c 3 2001:db8:10:2::10
docker exec ipv6lab-h1 ping -6 -I 2001:db8:10:20::100 -c 2 2001:db8:10:2::10
docker exec ipv6lab-h1 traceroute -6 -n 2001:db8:10:2::10
```

**Expected output:**

```text
# ip -6 route get 2001:db8:10:2::10
2001:db8:10:2::10 from :: via fe80::10:ff:fe00:1 dev eth0 proto ra src 2001:db8:10:1:10:ff:fe00:11 metric 1024 hoplimit 64 pref medium

# ping -6 -c 3 2001:db8:10:2::10
64 bytes from 2001:db8:10:2::10: icmp_seq=1 ttl=63 time=0.222 ms
64 bytes from 2001:db8:10:2::10: icmp_seq=2 ttl=63 time=0.131 ms
64 bytes from 2001:db8:10:2::10: icmp_seq=3 ttl=63 time=0.115 ms

# traceroute -6 -n 2001:db8:10:2::10
traceroute to 2001:db8:10:2::10 (2001:db8:10:2::10), 30 hops max, 80 byte packets
 1  2001:db8:10:1::1  0.078 ms  0.023 ms  0.020 ms
 2  2001:db8:10:2::10  0.042 ms  0.073 ms  0.028 ms
```

Notice that `h1` sends the packet to `r1`'s **link-local** next-hop (`fe80::10:ff:fe00:1`) learned from the Router Advertisement, and `r1` decrements the IPv6 Hop Limit from 64 to 63 before forwarding to `srv1` on Link B.

## Tear Down the Lab

```bash
docker compose down -t 1
```
