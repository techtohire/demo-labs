# TWAMP on real Cisco devices in GNS3

This lab accompanies **Live Demo: TWAMP on Real Cisco Devices in GNS3**. The routers are installed Cisco images, configured through their own telnet consoles. The Alpine host is the TWAMP endpoint, and WANEM is only a transparent impairment node.

| Node | Installed GNS3 template | Role | Interface and address |
| --- | --- | --- | --- |
| NEAR | Cisco IOSv 15.9.3-M12 (CML) | Transit router | Gi0/1 `10.10.20.1/24`; Gi0/0 `10.10.10.1/24` |
| SENDER-HOST | CML Alpine 3.23.3 Host | TWAMP control client and sender | eth0 `10.10.20.2/24` |
| WANEM | CML Alpine WANEM 3.23.3 | Transparent bridge and impairment | Ethernet0 ↔ Ethernet1; no routed address |
| FAR-CSR | Cisco CSR1000v 17.03.08a (CML) | TWAMP server and responder | Gi1 `10.10.10.2/24` |

See [network-diagram.png](network-diagram.png). All links are untagged; there are no VLANs. Connect SENDER-HOST eth0 to NEAR Gi0/1, NEAR Gi0/0 to WANEM Ethernet0, and WANEM Ethernet1 to FAR-CSR Gi1. On this host, each WANEM port uses `port_number: 0`; Ethernet0 is adapter 0 and Ethernet1 is adapter 1. The router template port labels in the GNS3 API are Ethernet0 and Ethernet1; those map to IOSv Gi0/0 and Gi0/1. The CSR template's Ethernet0 maps to Gi1.

The sender host runs `twampy` as an endpoint. The CSR accepts TWAMP control on TCP 862, and the example test uses sender UDP 20000 and reflector UDP 20001. The sender subnet is routed by NEAR; FAR-CSR has a static return route. No internet node is part of the recorded path.

## Bring up the Cisco devices

Apply [near-iosv.cfg](near-iosv.cfg) and [far-csr.cfg](far-csr.cfg) through the devices' direct consoles. Assign `10.10.20.2/24` to eth0 on SENDER-HOST and route `10.10.10.0/24` through `10.10.20.1`. Install Python and the open source Nokia `twampy` client on the endpoint. A temporary NAT link can be used to install packages, then removed before measurement.

Run the baseline from SENDER-HOST:

```sh
python3 -m twampy controller --padding 128 -i 1000 -c 12 10.10.10.2:20001 10.10.20.2:20000
```

While it runs, check `show ip sla twamp connection detail`, `show ip sla twamp connection requests`, and `show ip sla twamp session` on FAR-CSR. The `show ip sla twamp connection` command by itself is incomplete on these Cisco images; choose `detail` or `requests`.

## Impair, block, restore

On WANEM's own shell, remove its initial queue disciplines for a clean baseline. For the impairment, apply netem to both egress interfaces:

```sh
tc qdisc add dev eth0 root netem delay 80ms 10ms loss 5%
tc qdisc add dev eth1 root netem delay 80ms 10ms loss 5%
tc qdisc show dev eth0
tc qdisc show dev eth1
```

Run 100 low-rate probes at 100 ms spacing. The preflight sample showed 162.47 ms average round-trip delay, 8.98 ms round-trip jitter, and 12% round-trip loss. Exact loss varies with the random sample. Keep the rate low for virtual devices.

To break control, attach the defined `TWAMP-CONTROL-BLOCK` ACL inbound on FAR-CSR Gi1. A new client connection fails while the deny match count increments. Detach the ACL, then clear both WANEM queue disciplines:

```sh
tc qdisc del dev eth0 root
tc qdisc del dev eth1 root
```

Run the baseline command again. Interpret **round-trip** figures here. The one-way values can be skewed because the endpoint and router clocks are not synchronized.

## Device choice

IOSv accepted `ip sla server twamp` and `ip sla responder twamp`, but did not reflect UDP tests in preflight even when the sender was directly attached. The CSR1000v reflected those packets and produced real measurements, so the published responder is the installed CSR1000v image. IOSv remains a real Cisco transit router. The Alpine nodes never route the lab traffic.
