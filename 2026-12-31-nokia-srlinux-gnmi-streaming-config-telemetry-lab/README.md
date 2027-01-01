# Nokia SR Linux & Arista cEOS Atomic gNMI Config Push (`Set`/`Delete`), Schema Validation & Data-Plane Proof

Hands-on multi-vendor **Containerlab** (`v0.83.0`) lab pairing **Nokia SR Linux (`v26.7.2`)** and **Arista cEOS (`4.37.0F`)** with **OpenConfig `gnmic` (`v0.50.0`)** over gRPC/HTTP2 TLS (`:57400`, `json_ietf`).

- **Upstream GitHub Project:** [openconfig/gnmic](https://github.com/openconfig/gnmic) (~1,700+ stars) & [nokia/srlinux-container-image](https://github.com/nokia/srlinux-container-image)
- **Category:** Network Automation
- **How This Differs From Existing Telemetry Demos:** Instead of repeating a streaming-telemetry-only `gnmic` setup, this lab headlines on **atomic gNMI `Set` and `Delete` configuration mutations**, **server-side YANG schema rejection (`InvalidArgument` with zero partial commit)**, and **end-to-end multi-vendor eBGP data-plane verification** (`Nokia SR Linux AS 65401` <-> `Arista cEOS AS 65402` -> `host-b`), using a compressed `on-change` subscription strictly as a live state-confirmation check.

## Topology & Addressing

![Topology](gns3/topology.svg)

| Node | NOS / Image | Role | Interfaces & Addressing |
| --- | --- | --- | --- |
| `srl-leaf-1` | Nokia SR Linux `v26.7.2` (`ghcr.io/nokia/srlinux:latest`) | gNMI Target (`:57400` TLS) & eBGP Leaf (`AS 65401`) | `e1-1`: `10.75.0.1/30` (to Arista), `e1-2`: `10.75.10.1/24` (`host-a`), `lo0.0`: `10.75.100.1/32` (pushed atomically via `gnmic set`) |
| `arista-spine-1` | Arista cEOS `4.37.0F` (`ceos:4.37.0F`) | eBGP Spine Peer (`AS 65402`) | `Ethernet1`: `10.75.0.2/30`, `Ethernet2`: `10.75.20.1/24` (`host-b`) |
| `host-a` | Linux (`gnmic v0.50.0`) | gNMI Automation Controller | `eth1`: `10.75.10.10/24` |
| `host-b` | Linux | Remote Data-Plane Verification Client | `eth1`: `10.75.20.10/24` |

## Prerequisites

- Docker + Containerlab (`v0.83.0+`)
- Images: `ghcr.io/nokia/srlinux:latest`, `ceos:4.37.0F`
- `gnmic` (`v0.50.0+`, installed via [gnmic.openconfig.net](https://gnmic.openconfig.net))
- Python 3.10+ (for `scripts/verify.py` and `scripts/gnmi_audit_portal.py`)

## Replication Steps

### Option A — Deploy With Containerlab (`configs/topology.clab.yml`)
```bash
sudo containerlab deploy -t configs/topology.clab.yml --reconfigure
```
Apply base router configs from `configs/arista-spine-1.cfg` and `configs/srl-leaf-1.cli`, then run gNMI operations using `-e json_ietf` against SR Linux's management IP on port `57400`.

### Option B — Bootstrap Helper Script
```bash
python3 scripts/build_gns3_lab.py
```

## Key Demo Commands & Measured Live Results

1. **Capabilities & Typed `Get` (`json_ietf`):**
   ```bash
   gnmic -a "$SRL_MGMT_IP:57400" -u admin -p "$SRL_PASS" --skip-verify -e json_ietf capabilities | head -n 16
   gnmic -a "$SRL_MGMT_IP:57400" -u admin -p "$SRL_PASS" --skip-verify -e json_ietf get \
     --path '/network-instance[name=default]/protocols/bgp/neighbor[peer-address=10.75.0.2]/session-state'
   ```
   Returns `"session-state": "established"` while `10.75.100.1/32` is absent on `arista-spine-1` and `host-b` ping shows `100% packet loss`.

2. **Headline — Atomic gNMI `Set` -> Arista eBGP RIB -> `host-b` `0%` Loss:**
   ```bash
   gnmic -a "$SRL_MGMT_IP:57400" -u admin -p "$SRL_PASS" --skip-verify -e json_ietf set \
     --update-path '/interface[name=lo0]' --update-file /tmp/lo0_set.json \
     --update-path '/network-instance[name=default]/interface[name=lo0.0]' --update-file /tmp/ni_lo0_set.json
   ```
   Commits both paths atomically in one RPC; Arista cEOS installs `B E 10.75.100.1/32 [200/0] via 10.75.0.1, Ethernet1` and `host-b` reaches `10.75.100.1` with **`0% packet loss`** (measured average RTT `3.43 ms` in automated verify, `4.288 ms` on camera).

3. **YANG Schema Validation Rejection & Compressed `on-change` Verification:**
   Pushing an invalid enum (`"admin-state": "INVALID_ENUM_VALUE"`) plus an unknown leaf returns `rpc error: code = InvalidArgument` with zero partial commit. A compressed `gnmic subscribe --stream-mode on-change` stream confirms a live description update (`gNMI-Pushed-Service-Loopback` -> `gNMI-OnChange-Verified`) immediately.

4. **Atomic gNMI `Delete` Rollback & Restore:**
   ```bash
   gnmic -a "$SRL_MGMT_IP:57400" -u admin -p "$SRL_PASS" --skip-verify -e json_ietf set \
     --delete '/network-instance[name=default]/interface[name=lo0.0]' \
     --delete '/interface[name=lo0]'
   ```
   Withdraws `10.75.100.1/32` from Arista's RIB cleanly (`host-b` returns to `100% packet loss`), and re-applying restores `0% packet loss`.

## Verification & Cleanup

```bash
python3 scripts/verify.py
sudo containerlab destroy -t configs/topology.clab.yml --cleanup
```

## Further Learning & Consulting

- **Hands-on Udemy Courses:** https://www.udemy.com/user/ccai/
- **Consulting & Engineering Help:** https://techtohire.com and https://www.techtohire.com/about
