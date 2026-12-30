# BGP route flap dampening — live Cisco lab

Build host: mydell1, Ubuntu Linux. The lab is managed from the command line through the GNS3 v2 REST API and telnet consoles.

## Real devices

- ISP and CUST: **Cisco IOSv 15.9.3-M12 (CML)**, image `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`.
- ISP-HOST and CUST-HOST: **CML Alpine 3.23.3 Host**, image `cml-alpine/alpine-base-3-23-3.qcow2`.
- GNS3 server: 2.2.63, local API at `http://127.0.0.1:3080/v2`.

Cisco images are not included. Use your own authorized images and existing templates. Both routers run genuine Cisco IOS; Linux nodes are end hosts only.

```text
ISP-HOST --- Gi0/1 ISP Gi0/0 --- Gi0/0 CUST Gi0/1 --- CUST-HOST
              AS 65001                 AS 65002
```

| Segment | Router address | Host address | Purpose |
|---|---|---|---|
| Transit | ISP 10.0.0.1/30, CUST 10.0.0.2/30 | — | eBGP |
| ISP LAN | 10.10.10.1/24 | 10.10.10.10/24 | Real ping source |
| Customer test | 10.20.20.1/24 | 10.20.20.10/24 | Repeated withdrawal |
| Customer control | 10.30.30.1/24 | 10.30.30.10/24 | Exempt prefix |
| Customer maintenance | 10.40.40.1/24 | 10.40.40.10/24 | Break/fix |

The customer LAN has three address ranges on one physical interface. Removing a BGP network statement preserves the connected route and the destination host. This isolates BGP suppression from a physical outage. There are no NAT or Cloud nodes.

## Demonstration policy

`dampening.txt` applies a route-map on ISP. An explicit deny sequence exempts the control prefix from dampening; this is not a neighbor route filter and does not reject its advertisement. The permit sequence selects the test and maintenance prefixes.

`set dampening 1 750 2000 4` means a one-minute half-life, reuse at 750, suppression at 2000, and maximum suppression of four minutes. These are accelerated lab settings, not a production recommendation. The neighbor advertisement interval is zero to make this isolated experiment responsive.

Withdraw and restore only the test network statement on CUST. Inspect ISP with:

```text
show ip bgp
show ip bgp dampening parameters
show ip bgp dampening flap-statistics
show ip bgp dampening dampened-paths
show ip bgp 10.20.20.0
show ip route 10.20.20.0
```

From ISP-HOST, compare `ping -c 3 -W 1 10.20.20.10` with `ping -c 3 -W 1 10.30.30.10`. Restore the advertisement before assessing suppression. A withdrawn route can be unavailable without being dampened.

Use `clear ip bgp dampening` to clear the lab's dampening state; this is distinct from resetting an eBGP session. In production, prefer the appropriate prefix-scoped operation supported by the release.

## Maintenance break/fix

Change the route-map action to `set dampening 1 100 500 4`, then withdraw and restore the maintenance prefix once. Diagnose both route state and forwarding. Replace the action with `set dampening 1 750 6000 4`, clear stale dampening state, and repeat the maintenance flap. One withdrawal should no longer cause suppression.

The 6000 threshold reflects the minimum recommended in RIPE-580, but the short half-life and max-suppress interval remain lab choices. A production policy needs operational data and platform-specific testing. See `sources.txt`.

## Interpretation

A withdrawal adds a penalty; an attribute-only change can also add a smaller penalty. Penalty decays exponentially. Suppression and reuse are separate thresholds. A history entry preserves withdrawn-path information, while a dampened advertised path remains ineligible for selection. A healthy eBGP session does not prove that every prefix is usable.

BFD detects neighbor failure; it does not clear a prefix's dampening history. Graceful restart can retain stale paths and changes what a restart looks like to neighbors. Neither interaction is enabled or experimentally demonstrated here.

## Isolation and cleanup

The build runner records the preexisting project/container/network inventories and cleans up only its own project in a `finally` block. It stops nodes, closes and deletes that project, then records post-cleanup evidence. It does not modify other projects or system packages.

## Run the included scripts

Use a Python environment with `requests` and `pexpect` installed from `requirements.txt`; do not install system packages. Run `python run_lab.py`. It creates a uniquely named project using the exact installed template names, verifies the IOS CLI, configures the four nodes, and prints their live console ports. The script stays open until you press Enter; its `finally` block then removes only its project.

In another terminal, run `python exercise.py --count 4` to flap the test advertisement. Use `--prefix 10.40.40.0/24 --count 1` for the maintenance test after changing ISP's policy. Reapply `bgp dampening route-map DAMPEN` after policy edits and wait until `show ip bgp dampening parameters` confirms the intended operational values. Do not treat successful traffic while dampening is inactive or reconfiguring as a valid policy test.

The verified fix uses `set dampening 1 750 6000 4`. `fix-verification.txt` shows active parameters both before and after the clear, a recorded single-flap penalty, a best path, and four successful pings. The scripts are adaptations of the tested build workflow; the recording's original console evidence is preserved separately.

`policy-aggressive.txt` and `policy-fixed.txt` contain the exact ISP policy changes for the maintenance comparison. Apply one command at a time, wait for the operational parameter output, then use the maintenance exercise. Alpine's included `ip` is BusyBox: use `ip address show dev eth0` to inspect addresses; the `-br` option is unavailable on this image.
