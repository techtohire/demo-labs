# Control Plane Policing on a real Cisco router

This lab uses **Cisco IOSv 15.9.3-M12 (CML)** as a real GNS3 QEMU router on a Linux GNS3 server. The template disk is `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`; IOS identifies its running image as `flash0:/vios-adventerprisek9-m`. Two **CML Alpine 3.23.3 Host** QEMU nodes serve only as traffic source and receiver. Management is through the CLI.

Bring your own licensed images. This folder includes no vendor software, credentials, or disk images.

## Topology

```text
Source eth0                  CoPP-R1                         Receiver eth0
10.10.10.2/24  ---- Gi0/0 10.10.10.1/24
                         Gi0/1 10.20.20.1/24 ----             10.20.20.2/24
```

The source route uses the first router interface; the receiver route uses the second. Traffic addressed to the router enters the control-plane policy. Ordinary transit traffic to the receiver is routed across both interfaces.

## Build and configure

Use GNS3 2.2.x with the exact installed templates above. Query `/v2/templates` before creating nodes. Do not invent image paths or replace the router with a Linux host. Create a project named `live-demo-control-plane-policing-v2-<unique-id>`, add one IOSv and two Alpine nodes, and connect the links shown above. Start the nodes and open their GNS3-assigned telnet consoles on the server.

You can create and own the isolated project with `python3 gns3_lab.py --server http://127.0.0.1:3080`. The server endpoint is configurable. Keep that process running during the lab; pressing Enter or interrupting it executes scoped cleanup in a `finally` block.

Apply `router.cfg` to IOSv through its CLI, one command at a time. Run `source.sh` and `receiver.sh` inside the corresponding hosts as root, or enter their commands individually. The host scripts expose environment-variable overrides for addresses. If addresses change, update the corresponding router interface configuration too.

## Verification

1. Check `show version` and `show ip interface brief` on IOSv.
2. Check both host routes and establish low-rate reachability.
3. Run `show policy-map control-plane` before each traffic test.
4. Use the bounded commands in `tests.sh` from the source host. During the demonstration, run each command separately and inspect its result.
5. Recheck `show policy-map control-plane` and compare counter deltas.

The classifier selects ICMP echo requests. The policy rate is **8000 bits/second**, with **1500 bytes** of burst allowance; conform transmits and exceed drops. This intentionally low rate is for demonstration, not production guidance. This is a two-color test; no violate counter result is claimed. Class-default has no configured policing action.

Fresh preflight observed 1000 router-directed requests with 49 replies. Native counters showed 1003 matched packets including three earlier requests: 52 conformed and 951 exceeded, with exceed action drop. A 1000-request transit baseline and a concurrent transit test both received all 1000 replies. Exact counts and timings vary. Reproduce the result rather than expecting fixed counters.

Ping loss alone does not prove policing. Correlate loss with increasing exceeded counters and the drop action. Averaged rate fields can lag short tests. The metered byte size can include overhead beyond the ping payload. These QEMU results verify behavior at the shown load; they do not establish hardware capacity or safe production thresholds.

## Troubleshooting and rollback

Check `show access-lists COPP-ICMP`, `show class-map CM-ICMP`, `show policy-map PM-COPP`, and `show running-config | section control-plane`, in that order. Verify matching, rate units, actions, and attachment. An ACL deny in classification is a nonmatch, not an independent drop action.

To detach enforcement while preserving the definition:

```text
configure terminal
control-plane
no service-policy input PM-COPP
end
show policy-map control-plane
```

Restore with `service-policy input PM-COPP` under `control-plane`, then take a fresh counter baseline. Keep console access available during changes. Inventory legitimate routing and management traffic, measure peaks and bursts, and test rollback before a production rollout.

## Cleanup

Stop all nodes in **only the project you created**, close that project, then delete it through GNS3. Verify its project ID is absent. The supplied traffic commands have deadlines; `tests.sh` also traps exit to stop its own background process. Do not perform global Docker or GNS3 cleanup.

## Reference

[Cisco IOS QoS command reference: show policy-map control-plane](https://www.cisco.com/c/en/us/td/docs/ios/qos/command/reference/qos_book/qos_s4.html)

Fresh on-camera results are recorded in [VERIFICATION.txt](VERIFICATION.txt), including the simultaneous test and native counter deltas.
