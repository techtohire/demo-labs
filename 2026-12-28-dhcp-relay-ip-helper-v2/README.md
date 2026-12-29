# DHCP relay across two routed interfaces

Use an isolated GNS3 project. The router is **Cisco IOSv 15.9.3-M12 (CML)** with `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`. Supply your own licensed image. Use two **CML Alpine 3.23.3 Host** QEMU guests. The recording used native Windows GNS3 on MYDELL2 with WHPX. All three guests used 512 MB each. On this host the per-node option was `-accel whpx,kernel-irqchip=off`.

| Host | Router port | Host address | Router address |
| --- | --- | --- | --- |
| Client eth0 | Gi0/0 | DHCP | 10.10.0.1/24 |
| Server eth0 | Gi0/1 | 10.20.0.10/24 | 10.20.0.1/24 |

Create both links and boot the guests. Decline initial configuration if prompted. Enter enable mode on IOS. Apply **interfaces.ios** line by line. Verify both interfaces are up/up. Keep **relay.ios** for the second test. On both disposable Alpine hosts stop the default eth0 DHCP client if present. Check the PID belongs to that client before stopping it.

```sh
cat /run/udhcpc.eth0.pid
ps
kill "$(cat /run/udhcpc.eth0.pid)"
ip link set eth0 up
```

## Start the server

Copy the supplied pool file to /tmp/pool on the server. Use the following commands as root on the fresh guest.

```sh
ip addr add 10.20.0.10/24 dev eth0
ip route add default via 10.20.0.1
ip route get 10.10.0.1
touch /tmp/leases
udhcpd -f -a 20 /tmp/pool >/tmp/log 2>&1 &
cat /tmp/log
```

This single pool is only for the isolated lab. It can offer addresses to local broadcasts too. Start it after IOS has finished booting. The short local ARP probe cannot validate remote address availability.

## Compare both wires

Start Ethernet captures on both links. GNS3 normally launches uBridge directly. This recording used a project-local copy of the bundled uBridge with the two existing GNS3 tunnel pairs after the controller reported a launch error. Use native link capture on a working controller. Save classic untagged Ethernet pcap files as client.pcap and server.pcap in the same working directory as the scripts.

Run on the client before applying the helper, then repeat after entering **relay.ios** on the router.

```sh
udhcpc -n -q -t 2 -T 2 -i eth0
ip -4 addr show dev eth0
ip route
```

Expect a timeout first. After the change, check for a lease in the range .100 through .110 and a route through Gi0/0. The client exits on success. For renewal testing use a persistent client. On the server check `cat /tmp/log` and `dumpleases -f /tmp/leases`. If needed, signal the lab daemon with USR1 to flush leases.

Run these commands locally with Python 3.10 or newer. The readers assume complete captures from this quiet two-link lab. Compare uses the most recent client transaction. Options reads the last upstream ACK. Retries can add records.

```sh
python compare.py
python trace.py client.pcap 4
python trace.py server.pcap 4
python options.py
```

On the upstream Discover check hops 1, giaddr 10.10.0.1 and UDP 67 at both ends. Match transaction ID and hardware address across the two files. In the selecting Request check option 50 for the requested lease and 54 for the server. Option 3 in the ACK points to the client gateway.

## Reproduce the return path failure

On the disposable server run `ip route del default via 10.20.0.1`. On the client run `ip addr flush dev eth0` and repeat acquisition. Check both files for Discover. On the server run `ip route get 10.10.0.1`. Restore with `ip route add default via 10.20.0.1` and retry from the client. To undo relay use `no ip helper-address 10.20.0.10` under Gi0/0. Stop the captures, stop the three nodes and delete only the disposable project.

## If every address appears occupied

In the recorded lab, IOSv proxy ARP answered the server’s conflict probes for the entire remote pool. Check the server log, run `python arp.py` on the server capture and compare the MAC against `show interfaces Gi0/1`. Check `show ip interface Gi0/1` for proxy ARP. On this isolated segment only, apply the following change if needed.

```text
configure terminal
interface GigabitEthernet0/1
 no ip proxy-arp
end
```

If the disposable pool has only false reservations and no active leases, stop the instance started above using its actual PID. Run `truncate -s 0 /tmp/leases` on the lab server, restart the same daemon and retry acquisition. To flush the current lease table before reading it, send USR1 to that instance. Do not clear live lease files. Review proxy dependencies before changing a shared network.
