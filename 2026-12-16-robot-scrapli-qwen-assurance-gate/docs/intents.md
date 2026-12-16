# Network Assurance Intents

These plain-English network intents define the required operational state of the lab network (`vyos-r1`, `frr-core`, `vyos-r2`, and `client1`). Every configuration change pushed to the routers must preserve all intents below.

## 1. Routing Control Plane

### OSPF Adjacency (Area 0)
- `vyos-r1` (router ID `10.255.0.1`) must maintain a `FULL` OSPF neighbor adjacency with `frr-core` (`10.255.0.2`).
- `frr-core` (router ID `10.255.0.2`) must maintain a `FULL` OSPF neighbor adjacency with `vyos-r1` (`10.255.0.1`).

### eBGP Session (AS 65001 <-> AS 65002)
- `frr-core` (AS 65001) must maintain an `Established` eBGP session with `vyos-r2` (`10.23.0.2`, AS 65002) and receive at least `2` IPv4 unicast prefixes.
- `vyos-r2` (AS 65002) must maintain an `Established` eBGP session with `frr-core` (`10.23.0.1`, AS 65001) and receive at least `4` IPv4 unicast prefixes.

### Expected Routes in Routing Tables
- `vyos-r1` must have active IPv4 routes for `10.255.0.2/32`, `10.255.0.3/32`, and `198.51.100.0/24`.
- `frr-core` must have active IPv4 routes for `10.20.0.0/24`, `10.255.0.1/32`, `10.255.0.3/32`, and `198.51.100.0/24`.
- `vyos-r2` must have active IPv4 routes for `10.20.0.0/24`, `10.255.0.1/32`, and `10.255.0.2/32`.

## 2. Data-Plane Reachability

### Router Loopback Reachability
- `vyos-r1` must be able to ping `10.255.0.2` (`frr-core` loopback) and `10.255.0.3` (`vyos-r2` loopback).
- `vyos-r2` must be able to ping `10.255.0.1` (`vyos-r1` loopback) and `10.255.0.2` (`frr-core` loopback).

### Client-to-Far-Side Reachability
- `client1` (`10.20.0.10`) must be able to ping `198.51.100.1` (far-side LAN gateway on `vyos-r2`) and `10.255.0.3` (`vyos-r2` loopback).

## 3. Management Plane Security

### Management-Only SSH Listening Address
- `vyos-r1` must accept SSH (TCP port 22) ONLY on its management address `10.20.0.1` (not on wildcard `0.0.0.0`, `::`, or transit interfaces).
- `frr-core` must accept SSH (TCP port 22) ONLY on its management address `10.12.0.2` (not on wildcard `0.0.0.0`, `::`, or transit interfaces).
- `vyos-r2` must accept SSH (TCP port 22) ONLY on its management address `10.23.0.2` (not on wildcard `0.0.0.0`, `::`, or external interfaces).
