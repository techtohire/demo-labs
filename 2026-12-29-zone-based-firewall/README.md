# Cisco IOS Zone-Based Firewall — real GNS3 lab

Verified on mydell1, Ubuntu Linux, GNS3 2.2.63. Authorized defensive policy testing only. All firewall and NAT policy runs on the Cisco router; Linux nodes are endpoints. This lab is managed from the command line.

## Nodes

| Role | Existing template | Purpose |
|---|---|---|
| ZBF-R1 | Cisco IOSv 15.9.3-M12 (CML) | Real IOS ZBF, routing, NAT |
| INSIDE | CML Alpine 3.23.3 Host | User traffic and protected test web service |
| DMZ | CML Alpine 3.23.3 Host | HTTP, DNS, low-rate iperf3 |
| OUTSIDE-HOST | CML Alpine 3.23.3 Host | Outside policy tests |
| OUTSIDE-SW | Ethernet switch | Joins outside router port, test host and NAT |
| INTERNET-NAT | NAT | Real internet egress via existing virbr0 |

Router image: `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`, VIOS-ADVENTERPRISEK9-M, IOS 15.9(3)M12. Host image: `cml-alpine/alpine-base-3-23-3.qcow2`. No vendor images are distributed here. Supply authorized existing templates.

Gi0/0 connects to INSIDE, Gi0/1 to DMZ, Gi0/2 to OUTSIDE-SW. The outside switch also connects OUTSIDE-HOST and INTERNET-NAT. GNS3 REST is localhost:3080; device consoles use assigned local telnet ports.

## Build and cleanup

Run `python3 lab.py`. It inventories templates, saves project/Docker baselines, creates a uniquely named project, links its nodes and starts them. Keep it open while working on consoles. Enter or Ctrl-C invokes its `finally` block to stop, close and delete only its own project, then write `cleanup.txt`. No existing projects or templates are modified. This QEMU/built-in topology creates no Docker resources. Built-in nodes use the nodes endpoint because template instantiation does not accept these built-ins.

Allow IOSv several minutes to boot. Decline initial setup and enter privileged/configuration mode. Verify these help queries before applying policy:

```text
zone security ?
class-map type inspect ?
policy-map type inspect ?
zone-pair security ?
```

All four passed on the recorded image. If unsupported, try an existing real Cisco IOL XE 17.18.02, CSR1000v or Catalyst 8000V and repeat preflight. Never substitute a Linux firewall or simulated CLI. IOSv did not support changing the emulated console baud rate; that command is not needed or included.

## Addresses and host setup

| Interface/node | Recorded address |
|---|---|
| Router Gi0/0 / INSIDE | 10.10.10.1/24 / 10.10.10.10/24 |
| Router Gi0/1 / DMZ | 10.20.20.1/24 / 10.20.20.20/24 |
| Router Gi0/2 | DHCP: 192.168.122.155/24 |
| OUTSIDE-HOST | DHCP: 192.168.122.35/24 |
| GNS3 NAT gateway | 192.168.122.1 |

**DHCP leases can differ on a new build.** Read actual leases using `show ip interface brief` and `ip addr show eth0`. Update the two NAT-exemption destinations in `router.cfg` to the outside-host lease. Update the outside host's inside/DMZ routes to the router's outside lease. Adjust gateway references if your GNS3 NAT network differs.

Alpine console login is `root` with no password on this template. The supplied `*-startup.sh` scripts run **inside lab nodes**, never on the build host. First configure routing and NAT, before zone membership, and install these endpoint packages inside Alpine:

```sh
apk add curl bind-tools iperf3 dnsmasq python3 iproute2 openssh-client
```

Create `/srv/web/index.html` on INSIDE and DMZ with recognizable role-specific messages. Apply the respective startup scripts. To persist them across lab-node restarts, place them at `/etc/local.d/zbf.start`, mark executable, and enable Alpine's `local` service. No build-host system packages or sudo are needed.

Apply `router.cfg` over the actual IOS console, one command at a time. It contains interfaces, NAT, classifiers, policies, zone pairs and self-zone protection. The SSH classifier is only a firewall permission; it does not configure SSH authentication or a server. This demo manages IOS through its console and verifies self-zone reachability with ICMP. No secrets are included.

## Policy

- INSIDE → OUTSIDE: inspect HTTP, HTTPS, DNS, ICMP; default drop.
- INSIDE → DMZ: inspect those services plus scoped TCP/5201.
- OUTSIDE → DMZ: inspect only TCP/80 to the DMZ server.
- OUTSIDE → INSIDE: explicit default drop for observable counters.
- INSIDE → self: inspect management from the specific inside host.
- OUTSIDE → self: pass DHCP replies from the NAT gateway, default drop.
- DMZ → self: deny initiation. Unconfigured self-to-outside retains its default behavior, permitting router DHCP requests.

A deny in the NAT selection ACL means **do not translate**, not firewall drop. The exemptions preserve routed replies to the outside test host. Internet traffic remains overloaded. This is routed outside-to-DMZ testing, not public static-NAT publication. After changing NAT rules, clear old translations on this isolated lab router before retesting. NAT mapping does not replace ZBF state.

## Verified traffic

INSIDE:

```sh
curl -sS --max-time 8 http://10.20.20.20
dig +short +time=2 +tries=1 @10.20.20.20 web.lab
ping -c 3 -W 1 1.1.1.1
curl -sSI --max-time 10 https://example.com
iperf3 -c 10.20.20.20 -b 100K -l 1K -t 5
ping -c 2 -W 1 10.10.10.1
curl -sS --limit-rate 8 --max-time 180 https://example.com -o /tmp/internet.html &
```

OUTSIDE-HOST: DMZ HTTP succeeds; DMZ DNS/ICMP, inside HTTP and router ICMP fail:

```sh
curl -sS --max-time 6 http://10.20.20.20
dig +short +time=2 +tries=1 @10.20.20.20 web.lab
ping -c 2 -W 1 10.20.20.20
curl -sS --max-time 5 http://10.10.10.10
ping -c 2 -W 1 192.168.122.155
```

Router evidence:

```text
show zone security
show zone-pair security
show policy-map type inspect zone-pair sessions
show policy-map type inspect zone-pair IN-OUT sessions
show policy-map type inspect zone-pair OUT-DMZ
show policy-map type inspect zone-pair OUT-IN
show policy-map type inspect zone-pair OUT-SELF
show ip nat translations
```

Read initiator/responder tuples, established state and bytes in both directions. Correlate denied probes with drop counters, correct routes and a known-live service. Counters vary per run. Low-rate iperf is a policy check, not a performance benchmark.

## Break/fix

```text
configure terminal
policy-map type inspect INSIDE-EGRESS
 class type inspect USER-SERVICES
  no inspect
  pass
end
```

A fresh inside internet ping lost all three replies. Egress pass and reverse OUT-IN drop counters increased. Restore:

```text
configure terminal
policy-map type inspect INSIDE-EGRESS
 class type inspect USER-SERVICES
  no pass
  inspect
end
```

All three replies returned. Use new flows because existing state can obscure a policy-change test. Do not add a broad reverse permit to conceal missing inspection.

References: Cisco [ZBF design guide](https://www.cisco.com/c/en/us/support/docs/security/ios-firewall/98628-zone-design-guide.html) and [IOS configuration guide](https://www.cisco.com/en/US/docs/ios-xml/ios/sec_data_zbf/configuration/15-0m/sec-zone-pol-fw.html). Actual commands and behavior were verified on the named IOSv image.

## NAT order used in this lesson

For classic inside-to-outside NAT, routing selects the egress before source translation. For return traffic, destination translation restores the inside address before routing toward that host. ZBF still evaluates policy and state; its firewall ACL classifiers use inside-local and outside-global addresses in this design. See Cisco's [NAT order of operation](https://www.cisco.com/c/en/us/support/docs/ip/network-address-translation-nat/6209-5.html) and the IOS ZBF configuration guide linked above. The directly routed DMZ test does not use public static NAT or destination translation.
