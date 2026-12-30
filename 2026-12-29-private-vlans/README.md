# Private VLANs: real Arista EOS in GNS3

This lab was built and traffic-tested on mydell1, an Ubuntu Linux GNS3 2.2.63 server. It uses a real vendor network OS, not a Linux bridge, OVS replacement, or simulated terminal output. The lab is managed from the command line.

## Installed templates used

| Role | GNS3 template | Image / implementation |
| --- | --- | --- |
| Switch | **Arista cEOS-lab - LabForge** | **ceos:4.37.0F**; `show version` reports `4.37.0F-51574443.4370F.1 (engineering build)` |
| ISO-A, ISO-B, COMM-A, COMM-B | VPCS | GNS3 Virtual PC Simulator 0.8.6 |
| PROM-SERVER | CML Alpine 3.23.3 Host | `cml-alpine/alpine-base-3-23-3.qcow2` |

The switch makes every forwarding decision. VPCS generates endpoint probes. Alpine supplies the shared endpoint and does not route traffic or proxy ARP. No NAT, Cloud, or external-network node is used. Images are not included; the installed templates and authorized images must already exist.

## Topology and addressing

| Switch port | Endpoint | Address | VLAN / role |
| --- | --- | --- | --- |
| Ethernet1 | ISO-A | 10.100.0.11/24 | 101 / isolated |
| Ethernet2 | ISO-B | 10.100.0.12/24 | 101 / isolated |
| Ethernet3 | COMM-A | 10.100.0.13/24 | 102 / community |
| Ethernet4 | COMM-B | 10.100.0.14/24 | 102 / community |
| Ethernet5 | PROM-SERVER | 10.100.0.1/24 | 100 / primary, promiscuous side |

GNS3 adapter 0 is unused on the cEOS node; adapters 1–5 map to Ethernet1–5. All endpoint links use adapter 0, port 0. There is one shared IP subnet and three VLAN identifiers: primary 100 and secondaries 101/102.

EOS uses `private-vlan isolated primary vlan 100` or `private-vlan community primary vlan 100` under the secondary VLAN. An ordinary active VLAN serves as the primary. Access membership in the primary or secondary supplies the port role. Cisco's `switchport mode private-vlan` syntax is not EOS syntax.

## Reproduce

Use Python 3.10 or newer; the runner uses only the standard library and the included small telnet transport. No system-package changes are required.

```bash
python3 run_lab.py
# To keep this newly created lab open for manual console work until Enter:
python3 run_lab.py --interactive
```

The default server is `http://127.0.0.1:3080`. `--server` and `--console-host` can override that for another authorized GNS3 server. The installed templates must use the exact names above and a `local` compute.

The runner saves the template inventory and project/Docker baselines before creating anything. It creates a uniquely named project, adds nodes from existing templates, links them, starts them, configures the native EOS CLI over GNS3's auxiliary telnet console, and checks the traffic matrix. The main cEOS telnet console carries system startup logs; its auxiliary console launches `Cli`, the actual EOS CLI. Linux is not used to implement replacement switching.

Cleanup runs in a `finally` block: stop the known owned cEOS container with a bounded timeout, stop all project nodes through GNS3, close and delete this newly created project, then remove only a residual container ID known to have been created by this run. The bounded container stop handles an observed stall in this installed cEOS/GNS3 combination. No shared templates or pre-existing projects are changed. The transcript and cleanup log are written beside the script. The runner was end-to-end tested on this host: all ten required traffic assertions passed, and cleanup restored its Docker and network baseline. Template startup times may vary.

## Expected matrix

| Source → destination | Expected |
| --- | --- |
| ISO-A → ISO-B, and reverse | Deny |
| COMM-A → COMM-B, and reverse | Allow |
| COMM-A → ISO-A, and reverse | Deny |
| Each of the four hosts → PROM-SERVER | Allow |
| PROM-SERVER → ISO-A | Allow |

A blocked ping alone is not proof of isolation. The recording first verifies ordinary switching on the same links, then verifies both negative and positive assertions after applying the roles. `traffic-verification.txt` contains the measured preflight probes.

## Break / fix

On EOS, remove the isolated definition while retaining the VLAN and its host ports:

```text
configure terminal
vlan 101
no private-vlan
end
show vlan private-vlan
```

ISO-A now reaches ISO-B, and its server path fails. VLAN 101 has ordinary behavior. Its name can still say ISOLATED, so names are not proof of policy. Restore the relationship:

```text
configure terminal
vlan 101
private-vlan isolated primary vlan 100
end
```

Clear ISO-A's ARP cache with `clear arp`; retest the isolated peer (deny) and server (allow). Both assertions must recover.

A second exercise creates community 103 associated with primary 100 and moves Ethernet4 into it. COMM-A → COMM-B then fails, while COMM-B → server still works. Restore Ethernet4 to VLAN 102 and remove VLAN 103 afterward. See `break-fix-transcript.txt` and `second-community-transcript.txt`.

## Scope and preflight

Private VLANs enforce these Layer 2 forwarding permissions. An independently available routed path needs its own explicit policy. This server has IPv4 forwarding and proxy ARP disabled.

IOL L2 XE 17.18.02 failed during container startup. The Catalyst 9000V Q200 template booted as a UADP virtual platform but did not produce a working forwarding test in the attempted settings. NX-OSv 9300 10.6(2), after a per-node UEFI boot correction, accepted all PVLAN roles and passed community/isolation probes but failed all promiscuous-server paths; an ordinary-VLAN control reached the same server. Arista cEOS was the first tested candidate to pass the complete required matrix. These are observations for these installed images/settings, not blanket claims about physical platforms.

## Files and references

- `switch.cfg`: final native EOS configuration, no credentials.
- `endpoints.txt`: endpoint commands and inspection commands.
- `run_lab.py`, `telnet_console.py`: GNS3 build, verification, and cleanup.
- Traffic and fault transcripts: actual telnet output from preflight.
- `runner-validation.txt`: successful end-to-end build, ten traffic assertions, and cleanup proof.
- [Arista EOS VLAN configuration reference](https://www.arista.com/en/um-eos/eos-virtual-lans-vlans).

Lab publication: https://github.com/techtohire/demo-labs/tree/main/2026-12-29-private-vlans
