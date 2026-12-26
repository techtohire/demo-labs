# RPKI route origin validation with Routinator and FRRouting

Run four announcements through the same inbound BGP session twice. In monitor mode FRR selects all four paths. After the inbound route map takes effect, the edge keeps two paths. A short cache outage then shows why transport health and cached data need separate checks.

## Requirements and isolation

Use Bash, a Linux Docker Engine with Compose v2 or newer, and permission to run containers with the capabilities listed in docker-compose.yml. Tested on Ubuntu 24.04 under WSL with FRR 10.7.1. Run commands from this directory. Reserve project name `rpki-frr-demo` and subnet `10.245.71.0/24`. Check for conflicts before starting. Use a dedicated lab host where possible.

Run `docker compose pull` if the two images are missing. With the images available locally the exercise runs offline. The Compose file pins the NLnet Labs image by digest. The routers enable the bgpd RPKI module at startup. All three containers join a single internal bridge. There are no host port mappings or external peers. Keep the example isolated. The peer disables network import checks, and both routers allow eBGP without explicit policies for the initial test.

## Topology

```text
FRR peer                      FRR edge                    Routinator
AS 65020                      AS 65010                    SLURM assertions
10.245.71.3  --- eBGP ---->   10.245.71.2  <--- RTR ---   10.245.71.10
              four paths                    three VRPs    TCP 3323
```

Arrows show the flow of data. The edge initiates the RTR connection. Routinator runs with the bundled RIR trust anchors disabled. The warning about missing TALs is expected. Local assertions supply the validated ROA payloads (VRPs) used by the router. This experiment exercises RTR, origin validation and policy. It does not issue or validate signed public ROAs.

## Run the experiment

1. Start the services and load the optional Bash shortcuts.

   ```bash
   bash up.sh
   source tools.sh
   rtr
   vrps
   edge 'show bgp ipv4 unicast summary'
   bgp
   rib
   ```

   Look for `(connected)` beside the cache address, three IPv4 records and four selected routes. If startup times out, inspect `docker compose logs --tail 30` and run the cleanup below. The shell functions wrap `docker compose exec -T edge vtysh -c`. Run `bash check.sh` for the main views without shortcuts.

2. Compare the advertised origin AS 65020 with these expectations.

   | Announcement | Local authorization | State | After enforcement |
   | --- | --- | --- | --- |
   | 192.0.2.0/24 | AS 65020, /24 through /24 | Valid | Keep |
   | 198.51.100.0/24 | AS 65030, /24 through /24 | Invalid origin | Drop |
   | 203.0.113.0/25 | AS 65020, 203.0.113.0/24, maxLength 24 | Invalid length | Drop |
   | 10.77.0.0/24 | No covering record | NotFound | Keep |

   Read the first letter (V, I, N) separately from the BGP best path markers. A covering authorization with a matching origin and allowed length is enough for Valid. When coverage exists but no record matches both requirements the result is Invalid. Origin validation does not verify the entire AS path or establish intent.

3. Apply the policy and compare the retained inbound copy, accepted paths and routing table.

   ```bash
   cat enforce.sh
   bash enforce.sh
   sleep 5
   received
   bgp
   rib
   ```

   Sequence 10 denies Invalid. Sequence 20 permits the rest. The script applies ROV inbound and requests a soft inbound refresh. Expect four received with two filtered, two accepted and two BGP routes in the RIB. The running change disappears when the containers are removed.

4. Stop only the cache for a brief interval.

   ```bash
   docker compose stop cache
   sleep 15
   bash check.sh
   docker compose start cache
   rtr
   ```

   In the observed short outage the cache line lost its connected marker while the group heading remained. FRR retained three records and both accepted paths. Repeat `rtr` until the marker returns. Check `docker compose logs cache` if needed. The test does not cover expiration of stale records. The edge configuration sets an expiration interval of 600 seconds.

## Cleanup

Run this even after an interrupted exercise. It removes this Compose project and checks the lab and project labels for leftover containers, networks and volumes.

```bash
bash down.sh
```

Expect only column headings from all three inventories. There are no named volumes. Runtime changes stay inside the containers.

## References

- [Routinator manual and configuration](https://routinator.docs.nlnetlabs.nl/en/stable/manual-page.html)
- [FRRouting BGP and RPKI](https://docs.frrouting.org/en/latest/bgp.html#rpki)
- [RFC 8416, local exceptions](https://www.rfc-editor.org/rfc/rfc8416.html)
- [RFC 6811, BGP origin validation](https://www.rfc-editor.org/rfc/rfc6811.html)
- [RFC 8210, RTR](https://www.rfc-editor.org/rfc/rfc8210.html)
