# Live Demo Walkthrough: OpenConfig YANG config/state Pattern, Vendor Deviations & Validation in GNS3

## Intro & Viewer Resources
Welcome to this hands-on GNS3 lab bringing OpenConfig YANG modeling to life on dual real Arista cEOS 4.37.0F routers! Before we walk through `pyang`, `yangson`, real vendor deviations, and live `gnmic` gNMI RPCs, be sure to check out our networking and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Recording Flow
1. **Fabric Architecture (`gns3/topology.png`):** Introduce `NetOps-YANG-Controller` (`10.140.10.10`), `Edge-FRR-FW`, `Mgmt-Switch` (`10.140.20.0/24`), **Arista-cEOS1 (`AS 65401`, `:6030`)**, **Arista-cEOS2 (`AS 65402`, `:6030`)**, live eBGP link `172.16.140.0/30`, and blocked `WAN-Attacker` (`198.51.100.20`).
2. **Perimeter Isolation (`T1`):** Prove `Edge-FRR-FW` drops external WAN attempts to reach `:6030` on both cEOS routers.
3. **OpenConfig `config`/`state` Tree & Vendor Deviations (`T2`):** Run `pyang -f tree` on `openconfig-interfaces.yang` highlighting `+--rw config` vs `+--ro state`, then re-run with `--deviation-module corp-ceos-interfaces-deviations.yang` showing `loopback-mode` removed (`not-supported`) and MTU bounded to `68..9214`.
4. **Pre-Flight RFC 7951 JSON Validation (`T3`):** Run `/usr/local/bin/yang-validate.py` via `yangson` showing valid OpenConfig JSON approved while read-only `state` writes, `mtu: 70000`, and unknown leaves are rejected BEFORE hitting any router.
5. **Live gNMI Capabilities & Vendor Deviations (`T4`):** Run `gnmic capabilities` against both **Arista-cEOS1** and **Arista-cEOS2** showcasing 303 supported models including 133 OpenConfig models, 43 real Arista deviation modules, and 37 Arista augment modules (`arista-intf-augments`).
6. **Live `config` -> `state` Convergence, Read-Only Rejection, eBGP State & PCAP (`T5`–`T6`):** Update `/config/description` via `gnmic set`, confirm `/state/description` converges alongside `oper-status: UP` and `arista-intf-augments:inactive: false`, prove live Arista cEOS rejects writes to read-only `/state/oper-status`, verify OpenConfig BGP `ESTABLISHED` state on both routers, and inspect `captures/openconfig-gnmi-fabric.pcap` confirming zero WAN leakage.

## Outro & Next Steps
Thanks for watching this live GNS3 lab on OpenConfig YANG data modeling, vendor deviations, and gNMI validation! To master OpenConfig, gNMI, BGP, and cloud network automation, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
