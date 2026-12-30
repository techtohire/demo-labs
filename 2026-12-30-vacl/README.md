# Live VACL lab — 2026-12-30

This lab uses real Cisco software in GNS3 2.2.63 on mydell1 (Ubuntu Linux), managed through direct telnet consoles. It does not use a Linux switch, NAT/Cloud node, or an external test segment.

| Node | Existing GNS3 template | Image |
|---|---|---|
| SW1 | Cisco IOSvL2 2020 (CML) | cisco-iosvl2/cisco-iosvl2-2020.qcow2 |
| R1 | Cisco IOSv 15.9.3-M12 (CML) | cisco-iosv/cisco-iosv-15-9-3-m12.qcow2 |
| CLIENT, WEB, ATTACKER, REMOTE | CML Alpine 3.23.3 Host | cml-alpine/alpine-base-3-23-3.qcow2 |

No Cisco images or third-party packages are distributed here. Use your licensed local templates.

![Network diagram](network-diagram.png)

| SW1 interface | Peer | Mode |
|---|---|---|
| Gi0/0 | CLIENT eth0, 10.10.10.11/24 | Access VLAN 10 |
| Gi0/1 | WEB eth0, 10.10.10.20/24 | Access VLAN 10 |
| Gi0/2 | ATTACKER eth0, 10.10.10.66/24 | Access VLAN 10 |
| Gi0/3 | R1 Gi0/0 | 802.1Q trunk, VLANs 10 and 20 |
| Gi1/0 | REMOTE eth0, 10.20.20.40/24 | Access VLAN 20 |

R1 subinterfaces Gi0/0.10 and Gi0/0.20 provide gateways 10.10.10.1/24 and 10.20.20.1/24. The VACL attaches only to VLAN 10 on SW1. CLIENT/ATTACKER to WEB is bridged locally. CLIENT to REMOTE crosses R1.

## Reproduce

Run `python3 build.py` from this directory. It inventories existing templates, creates one uniquely named project, wires its six nodes, and prints console commands. It does not modify existing projects. Retain the generated `vacl-state.json` for cleanup.

Use direct telnet to the printed console ports. The unconfigured Alpine image accepts root with an empty password in this isolated lab; no credentials are embedded in the scripts. The Cisco startup dialog can be answered `no`, followed by Return and `enable`.

Apply the supplied switch/router configs to the corresponding device. Prepare host addresses with `host-setup.sh` inside each end host. These Alpine host runtime changes do not survive a node reboot in this image; rerun setup after restarting. The stock host has netcat but lacks curl and httpd. The recorded build supplied curl, its libraries, and busybox-extras on a read-only ISO, extracted under `/opt/tools`, without installing Ubuntu system packages or adding lab internet access. See `prepare-tools.py` for the offline ISO preparation procedure.

The recorded application server uses `busybox-extras httpd -p 80 -h /www` and `tcpsvd 0.0.0.0 5001 cat`. The latter handles repeated TCP echo connections. All probes are low rate and bounded by short timeouts.

## Policy and acceptance tests

`vacl-policy.cfg` selects ATTACKER-to-WEB TCP ports 80 and 5001 using ACL **permit** entries. Sequence 10 **drops** matches; sequence 20 unconditionally **forwards** the remainder. The ACL is a selector in this context, not a directly attached router ACL.

With the filter removed, both sources must reach HTTP. With it applied, CLIENT HTTP/TCP succeed; ATTACKER HTTP times out and its TCP echo returns no marker. ATTACKER ping remains successful. CLIENT-to-REMOTE ping confirms the routed control path.

Use `break-fix.txt` to remove sequence 20 deliberately, diagnose the resulting legitimate-flow failure, restore it, and retest both permitted and denied traffic. The initial `show access-lists` had no counters; the later recorded diagnosis displayed three HTTP matches and two TCP echo matches. The evidence is the actual application/ICMP results paired with `show vlan access-map` and `show vlan filter`.

The IP-match fall-through demonstrated here must not be generalized to every non-IP EtherType. Platform support, PACL coexistence/precedence, capture/logging actions, and physical TCAM programming require model/release-specific checks. A virtual image is not proof of ASIC capacity or line-rate behavior.

## Cleanup

Run `python3 cleanup.py` in the directory containing the generated state file. It verifies the project identity, stops its nodes, closes it, and deletes only that project. Remove any separately copied tools ISO that you created after the project is gone. The recorded build's cleanup evidence is included with the video QA outputs.
