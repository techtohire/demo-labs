# Command sequence

Run each command on the named node, in the listed order. Review the output before proceeding. The video uses a paged live telnet viewer; these are the actual commands sent to Cisco and Alpine consoles.

## Verify the router and traffic receiver

R1:

```text
show version | include Cisco IOS Software|System image file
```

R1:

```text
show ip interface brief
```

R1:

```text
show running-config | section ip dhcp
```

SERVER:

```text
ip addr show dev eth0
```

SERVER:

```text
ps | grep [i]perf3
```

## Configure the secured access port

SW1:

```text
show version | include Cisco IOS Software|System image file
```

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
switchport mode access
```

SW1:

```text
switchport access vlan 10
```

SW1:

```text
spanning-tree portfast
```

SW1:

```text
switchport port-security
```

SW1:

```text
switchport port-security maximum 1
```

SW1:

```text
switchport port-security mac-address sticky
```

SW1:

```text
switchport port-security violation shutdown
```

SW1:

```text
no shutdown
```

SW1:

```text
end
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

## Learn the client and establish real traffic

CLIENT:

```text
udhcpc -i eth0 -n -q -t 3
```

CLIENT:

```text
ip addr show dev eth0
```

R1:

```text
show ip dhcp binding
```

SW1:

```text
show port-security
```

SW1:

```text
show port-security address
```

SW1:

```text
show mac address-table interface GigabitEthernet0/1
```

SW1:

```text
show running-config interface GigabitEthernet0/1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

CLIENT:

```text
iperf3 -c 10.20.20.2 -u -b 100K -t 4
```

## Protect: drop the unknown source quietly

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
switchport port-security violation protect
```

SW1:

```text
end
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:22
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:11
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

## Restrict: preserve service and expose violations

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
switchport port-security violation restrict
```

SW1:

```text
end
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:22
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

SW1:

```text
show logging | include PSECURE
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:11
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

## Shutdown: diagnose and recover the legitimate user

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
switchport port-security violation shutdown
```

SW1:

```text
end
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:22
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

SW1:

```text
show interfaces status err-disabled
```

SW1:

```text
show logging | include ERR_DISABLE
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:11
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
shutdown
```

SW1:

```text
no shutdown
```

SW1:

```text
end
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

## Automatic recovery and its operational boundary

SW1:

```text
configure terminal
```

SW1:

```text
errdisable recovery cause psecure-violation
```

SW1:

```text
errdisable recovery interval 30
```

SW1:

```text
end
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:22
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

CLIENT:

```text
ping -c 2 -W 1 10.20.20.2
```

SW1:

```text
show errdisable recovery | begin Timer interval
```

CLIENT:

```text
ip link set eth0 down
```

CLIENT:

```text
ip link set eth0 address 02:00:00:00:00:11
```

CLIENT:

```text
ip link set eth0 up
```

CLIENT:

```text
ip route replace default via 10.10.10.1
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

## Aging: sticky, dynamic, and static eligibility

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
switchport port-security aging time 1
```

SW1:

```text
switchport port-security aging type inactivity
```

SW1:

```text
switchport port-security aging static
```

SW1:

```text
end
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

SW1:

```text
show running-config interface GigabitEthernet0/1
```

R1:

```text
show ip dhcp binding
```

SW1:

```text
show port-security address
```

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
no switchport port-security mac-address sticky
```

SW1:

```text
end
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

SW1:

```text
show port-security address
```

SW1:

```text
show running-config interface GigabitEthernet0/1
```

R1:

```text
show ip arp
```

R1:

```text
show ip dhcp binding
```

SW1:

```text
show port-security interface GigabitEthernet0/1
```

SW1:

```text
show interfaces GigabitEthernet0/1 switchport | include Operational Mode|Access Mode VLAN|Voice VLAN
```

SW1:

```text
show port-security address
```

CLIENT:

```text
ping -c 3 -W 1 10.20.20.2
```

SW1:

```text
show port-security address
```

## Voice-data limits and saving sticky entries

SW1:

```text
configure terminal
```

SW1:

```text
interface GigabitEthernet0/1
```

SW1:

```text
no switchport port-security aging time
```

SW1:

```text
no switchport port-security aging static
```

SW1:

```text
switchport port-security mac-address sticky
```

SW1:

```text
switchport voice vlan 20
```

SW1:

```text
switchport port-security maximum 2
```

SW1:

```text
switchport port-security maximum 1 vlan access
```

SW1:

```text
switchport port-security maximum 1 vlan voice
```

SW1:

```text
no switchport voice vlan
```

SW1:

```text
switchport port-security maximum 1
```

SW1:

```text
end
```

SW1:

```text
show running-config interface GigabitEthernet0/1
```

SW1:

```text
write memory
```

SW1:

```text
show startup-config | include switchport port-security
```

CLIENT:

```text
iperf3 -c 10.20.20.2 -u -b 100K -t 4
```
