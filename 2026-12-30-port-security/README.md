# Switch port security — real Cisco GNS3 lab

This lab runs on a Linux GNS3 2.2 server and is managed from the command line over telnet consoles. Supply your own licensed Cisco images through existing GNS3 templates.

| Node | Real template | Purpose |
|---|---|---|
| SW1 | Cisco IOSvL2 2020 (CML) | Port-security enforcement on Gi0/1 |
| R1 | Cisco IOSv 15.9.3-M12 (CML) | DHCP server and gateway |
| CLIENT | CML Alpine 3.23.3 Host | Legitimate source, then controlled MAC change |
| SERVER | CML Alpine 3.23.3 Host | Ping target and low-rate iperf3 receiver |

SW1 image: `cisco-iosvl2/cisco-iosvl2-2020.qcow2`.
R1 image: `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`.
Host image: `cml-alpine/alpine-base-3-23-3.qcow2`.

```text
CLIENT eth0 — SW1 Gi0/1 [VLAN 10] Gi0/0 — R1 Gi0/0
                                           R1 Gi0/1 — SERVER eth0
```

![Recorded port-security lab: CLIENT, SW1, R1, SERVER](network-diagram.png)

The full-resolution diagram labels both ends of every recorded link. SW1 Gi0/1 is the secured VLAN 10 access port (sticky learning, maximum 1); Gi0/0 is the VLAN 10 access connection to R1. The video also shows this same four-node topology rebuilt in a separate GNS3 project, with all nodes running, before returning to the original console recording.

CLIENT receives a real DHCP lease in 10.10.10.0/24 from R1. SERVER uses 10.20.20.2/24; R1 uses .1 on each subnet. There is no NAT or Cloud node. iperf3 is installed on the end hosts from an offline Alpine package, staged through their consoles. No switch or router is simulated with Linux.

The legitimate client MAC is 0200.0000.0011; the controlled unknown MAC is 0200.0000.0022. Stop Alpine's background udhcpc once, then obtain the demonstration lease with `udhcpc -i eth0 -n -q`. Preserve the assigned address and restore the default route after each deliberate link-down/link-up MAC change. Otherwise a local routing failure can be mistaken for a port-security drop.

## Observed platform behavior

- Maximum 1, sticky learning, protect, restrict, shutdown, static-aging eligibility, absolute/inactivity aging and psecure-violation recovery are accepted by IOSvL2.
- Protect drops the unknown source without increasing the security violation counter in this test.
- Restrict drops the unknown source while keeping the port up and increases the counter.
- Shutdown puts Gi0/1 in err-disabled state. Restoring the legitimate MAC alone does not recover the port.
- `shutdown` then `no shutdown` recovers the port after the unknown source is removed.
- A 30-second recovery interval is used only to make the recovery observable in the lab.
- IOSvL2 accepts `switchport voice vlan 20`, but rejects `switchport port-security maximum 1 vlan access` and the corresponding `vlan voice` command. Do not assume per-VLAN maximum support on this image.

Counters can include background traffic. Compare before and after values; do not expect the counter to equal the number of ping commands.

## Reproduce

1. Run `python3 build_lab.py` on the Linux GNS3 server. It inventories existing templates, creates an isolated project, prints console ports, and cleans up its project in a `finally` block when you press Enter or interrupt it. Keep that process open while using the consoles. It does not install images or system packages.
2. Boot SW1 and check `switchport port-security ?` on an access interface. Check maximum, sticky, violation, aging, and `errdisable recovery cause psecure-violation`. If required core support is absent, validate an existing real Cisco IOL L2 XE or Cat9kv template; do not substitute a Linux switch.
3. Configure R1 from `R1.cfg`. On SW1 create VLAN 10, set Gi0/0 to an access port in VLAN 10, and initially leave Gi0/1 without port security. `SW1.cfg` is the **final** configuration and contains the saved legitimate sticky entry; do not paste that entry before demonstrating first-source learning.
4. Install iperf3 on the two Alpine end hosts. The recording used Alpine v3.23 x86_64 `iperf3-3.19.1-r1.apk` staged offline from Alpine's official package mirror. Its libcrypto dependency was already present. No package or third-party source is bundled here. Do not add a NAT/Cloud node for this lab.
5. Run `server.sh` inside SERVER. On CLIENT stop background udhcpc, set the legitimate MAC, and defer the DHCP request until the security configuration below is complete. `client.sh` contains the complete endpoint sequence.
6. Follow the command-by-command sequence in `commands.md`. Compare operational state and counters before and after each source change. Run the MAC helper only inside CLIENT.
7. Finish with a low-rate traffic retest, inspect startup configuration, and close the builder to clean up its isolated project.

## Aging observation

With a one-minute inactivity timer and static-aging eligibility enabled, the sticky entry remained present with a dash in its age column. `no switchport port-security mac-address sticky` changed it to `SecureDynamic`; its countdown then expired while the client was quiet. This image processes expiration on a timer, so allow additional time beyond the nominal minute and observe the actual table. Traffic learned the original address again. Static-aging eligibility and inactivity timer behavior are separate controls.

The traffic tests demonstrate source-MAC admission, not user authentication. A copied permitted MAC can satisfy a MAC-based policy. Validate coexistence with any identity-based access or DHCP inspection design on the actual target platform.

## Evidence and scope

`verification.txt` contains the real telnet mode-comparison output. `aging-tests.txt` and `aging-expiration.txt` document observed aging. Cisco image files, credentials, virtual disks, cloned repositories, and Python environments are intentionally excluded. The recording used no NAT/Cloud node, no synthetic device output, and no non-Cisco switch/router substitute.

For console-only package staging, download the matching Alpine APK on the build host, log in to the target Alpine console as root, then run `python3 install_iperf_offline.py CONSOLE_PORT /path/to/iperf3.apk`. The helper transfers that local file and invokes `apk add --no-network` inside the endpoint. Supply any missing dependencies for your image separately; it does not fetch or install packages on the build host.

The recorded DHCP table includes an initial boot lease for the Alpine image's original MAC and the later demonstration lease for 0200.0000.0011. Only the latter is the secured test identity. This is another example of DHCP bindings and secure-MAC admission being independent state; the earlier binding does not grant access through SW1.
