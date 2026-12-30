# uRPF on real Cisco routers — 2026-12-29

This isolated GNS3 lab demonstrates source-address validation with ordinary,
low-rate ping traffic through real Cisco virtual routers. No NAT or Cloud node
is used. Management is from the command line, using the GNS3 v2 REST API and
127.0.0.1 telnet consoles.

## Devices and purpose

| Node | Existing GNS3 template | Purpose |
|---|---|---|
| EDGE | Cisco IOSv 15.9.3-M12 (CML) | Provider edge; ingress uRPF enforcement |
| CUST | Cisco IOSv 15.9.3-M12 (CML) | Customer router and second return path |
| SERVER | CML Alpine 3.23.3 Host | Destination on EDGE's LAN |
| CLIENT | CML Alpine 3.23.3 Host | Normal and explicitly selected test sources |

Router disk: `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`.
Host disk: `cml-alpine/alpine-base-3-23-3.qcow2`.
The observed router release is Cisco IOS **15.9(3)M12**. The actual CLI returned
both `rx` and `any` under `ip verify unicast source reachable-via ?`, and
`show ip cef` confirmed an active FIB before the test configuration was built.
Linux nodes are end hosts only. Their raw GNS3 image uses a local root console;
CML's usual user bootstrap is not applied by this GNS3 template.

## Topology

```
SERVER eth0 ─ EDGE Gi0/2
                Gi0/0 ───────── Gi0/0 CUST ─ Gi0/2 ─ CLIENT eth0
                Gi0/1 ───────── Gi0/1
```

| Segment | EDGE | CUST / host |
|---|---|---|
| Primary link | Gi0/0: 10.0.0.1/30 | Gi0/0: 10.0.0.2/30 |
| Secondary link | Gi0/1: 10.0.1.1/30 | Gi0/1: 10.0.1.2/30 |
| Server LAN | Gi0/2: 198.51.100.1/24 | SERVER: 198.51.100.10/24 |
| Customer LAN | — | CUST Gi0/2: 192.0.2.1/24; CLIENT: 192.0.2.10/24 |
| Secondary test source | — | CLIENT: 203.0.113.10/32 |

CUST always sends requests for the server LAN over the primary link. Moving
EDGE's customer-LAN route to the secondary link creates the asymmetry without
changing CLIENT's address or request path.

## Reproduce

Use an Ubuntu host with GNS3 2.2.63 at `http://127.0.0.1:3080`, the two named
templates already installed, working KVM, and Docker inventory access. No
system package changes are needed. Install the listed Python dependencies in
your own virtual environment outside this published lab folder, then run:

```sh
python run_lab.py
```

The script creates a uniquely named project, boots the four nodes, configures
and tests the feature, saves console output in `run-output`, and stops, closes,
and deletes only its own project in a `finally` block. It does not distribute
Cisco images or alter existing templates. A fresh IOSv boot can take several
minutes; console commands wait for prompts rather than relying on short fixed
delays. The baseline configs and host setup scripts are included for manual use.

## Verified comparisons

Every traffic batch uses four echo requests, one second apart.

| State | Ordinary source | Secondary source |
|---|---|---|
| Symmetric routing, no uRPF | 4/4 replies | Not tested |
| Symmetric routing, strict `rx` | 4/4 replies | 0/4; four verification drops |
| Asymmetric routing, strict `rx` | 0/4; four further verification drops | Not needed |
| Asymmetric routing, loose `any` | 4/4 replies | 0/4 |
| Loose `any`, default and reply host route installed | Not needed | 0/4 |
| Loose `any allow-default`, same routes | Not needed | 4/4 |
| Loose `any 10`, ACL 10 permits only the secondary host | Not needed | 4/4; four ACL matches |
| Restored symmetric strict `rx` | 4/4 replies | 0/4 |

`test-results.json` contains the actual verification command responses.
`recording-results.json` independently confirms the recorded traffic, FIB and
counter results, including the final restoration. Console idle timeout is
disabled in the baseline for long demonstrations.
`show cef interface` confirmed the installed input feature. Interface
verification counters and `show ip traffic` supplied debug-free evidence.
Counters are cumulative: compare deltas around each batch. Suppressed
verification events must not be mistaken for ordinary discarded traffic.

## Key commands

```text
interface GigabitEthernet0/0
 ip verify unicast source reachable-via rx
!
show cef interface GigabitEthernet0/0
show ip interface GigabitEthernet0/0
show ip cef 192.0.2.10
show ip traffic
```

Replace `rx` with `any` for loose mode. The demonstrated default option is
`ip verify unicast source reachable-via any allow-default`. The narrow exception
is `access-list 10 permit host 203.0.113.10`, referenced by
`ip verify unicast source reachable-via any 10`.

Strict mode binds a usable source FIB path to ingress. Loose mode removes the
interface requirement; it does not establish customer-prefix ownership. A VRF
changes the forwarding context rather than providing a third strict/loose mode.
This lab uses only the global IPv4 table. IPv6 and allow-self-ping are not claimed
as tested. A default route is excluded unless explicitly allowed. The verify
ACL is consulted after a failed reverse-path check; it differs from an ordinary
inbound access-group.

## References

- [Cisco IOS command reference](https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/ipswitch/command/isw-cr-book/isw-i1.html)
- [Cisco CML Alpine node documentation](https://developer.cisco.com/docs/modeling-labs/alpine/)
- [BCP 38 / RFC 2827](https://www.rfc-editor.org/rfc/rfc2827)
- [BCP 84 / RFC 3704](https://www.rfc-editor.org/rfc/rfc3704)

The video build runs its own Xvfb display; it never captures the host's physical
displays. The full production workspace is
`/media/superuser/nvme4tb/codex-demos/live-demo-urpf-gns3` on mydell1.
