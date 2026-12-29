# BPDU Guard on Gi0/0

Reproduce a port shutdown and manual recovery on an isolated, single-path Ethernet segment. Use two licensed **Cisco IOSvL2 2020 (CML)** QEMU nodes with image `cisco-iosvl2/cisco-iosvl2-2020.qcow2` and one **CML Alpine 3.23.3 Host** using DHCP. Supply your own authorized images. No internet uplink or web UI is needed.

    EDGE Gi0/0 ─── Gi0/0 SOURCE Gi0/1 ─── eth0 CLIENT
    VLAN 1 SVI           VLAN 1 SVI           DHCP
    192.0.2.1/24         192.0.2.2/24         192.0.2.10 in the recording

## Bring up the path

1. Create a disposable GNS3 project. Use two e1000 adapters per switch, one inter-switch cable and one client cable. Leave all other adapters disconnected. This run used native GNS3 on MYDELL2 with WHPX and kernel-irqchip=off on these nodes. No vendor files are included.
2. Open the Telnet consoles. Apply SOURCE.ios first, one command at a time. The interface filter is a **lab-only** way to hold back BPDUs while passing client traffic. Never add a parallel path. Filtering suppresses loop protection. The lower numeric bridge priority makes SOURCE advertise reliably when released.
3. Apply EDGE.ios on EDGE. The default access VLAN is 1. Start the client with DHCP. Allow the client-facing port to converge. The test uses the lease discovered on EDGE. Substitute the actual address in every ping.
4. In the lab, check the link in both directions. An optional QEMU filter-dump capture on adapter zero at both switches lets you compare source addresses for frames sent to 01:80:c2:00:00:00. Only EDGE should transmit spanning-tree BPDUs on that link during the baseline.

## Establish a baseline on EDGE

```text
show running-config interface gi0/0
show spanning-tree interface gi0/0 detail
show interfaces status err-disabled
show errdisable detect | include bpduguard
show ip dhcp binding
ping 192.0.2.10
show mac address-table interface gi0/0
```

Look for designated forwarding, PortFast edge mode, Guard enabled, no err-disabled entry and replies from the client. Confirm the same dynamic client MAC on SOURCE Gi0/1. A lease may remain valid during a fault.

## Trigger on SOURCE

Keep the EDGE console open. On SOURCE run each line separately.

```text
configure terminal
interface gi0/0
no spanning-tree bpdufilter enable
end
```

On EDGE, collect evidence before the reset.

```text
show interfaces status err-disabled
show logging | include BPDUGUARD|ERR_DISABLE
show spanning-tree interface gi0/0 detail
ping 192.0.2.10
show errdisable recovery | include bpduguard|interval
```

Expect Gi0/0 with reason bpduguard, a SPANTREE receive message followed by a port-manager error, and loss of reachability. The displayed recovery interval is relevant only when recovery for this cause is enabled. If there is no violation, check the actual sender, VLAN and physical mapping. An outgoing BPDU on EDGE alone proves nothing about reception.

## Restore service

In production remove the unauthorized bridge. Here restore the isolated SOURCE test condition first.

```text
configure terminal
interface gi0/0
spanning-tree bpdufilter enable
end
show running-config interface gi0/0
```

On EDGE confirm the original fault is still present. Reset only the affected interface.

```text
show interfaces status err-disabled
configure terminal
interface gi0/0
shutdown
no shutdown
end
show interfaces status err-disabled
show spanning-tree interface gi0/0 detail
ping 192.0.2.10
show mac address-table interface gi0/0
show running-config interface gi0/0
```

Verify forwarding, client replies and the original Guard policy. If the port trips again, isolate the remaining sender before retrying. Stop the nodes, close and delete only the disposable project.
