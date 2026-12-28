# Discovering directly connected neighbors with LLDP

Compare an actual carrier failure with silence from one LLDP transmitter. Two Alpine 3.22 containers run [lldpd](https://github.com/lldpd/lldpd). A veth pair joins their network namespaces directly.

| Device | Discovery port | Test address | Chassis MAC |
| --- | --- | --- | --- |
| Leaf | swp1 | 192.0.2.1/30 | 02:00:00:00:01:01 |
| Edge | uplink | 192.0.2.2/30 | 02:00:00:00:02:01 |

## Run

Use a disposable Linux Docker host or a WSL distribution with its own local Docker Engine. The host needs Bash, iproute2, root privileges and access to Alpine repositories. The Docker daemon and the script must see the same process IDs. A remote Docker context will not work.

From this folder, run `sudo bash run.sh`. The script prints live results, pauses for advertisements and removes both containers and the download network on exit. It uses the Alpine image if present. Docker can pull it on first launch. No published ports or volumes are needed.

For a stepwise run, open a root Bash shell here and follow the commands in run.sh one line at a time. Keep the same shell after sourcing devices.sh. The helper functions run commands inside each named device. The wire function uses host privileges to create both ends directly inside the target namespaces. The separate lldp-demo-net bridge provides package access. Only swp1 and uplink participate in discovery. Both device configurations go to `/etc/lldpd.conf`.

## Read the evidence

1. Before Edge starts its daemon, Leaf should reach Edge with ping and have an empty neighbor table.
2. Capture incoming EtherType 0x88cc on Leaf. Match the chassis ID and port ID subtypes and values with the table. Look for Edge and uplink. Check the reverse direction for Leaf and swp1. Additional capabilities depend on the host.
3. Compare the three second cadence with the twelve second lifetime. The short timers are for this exercise.
4. Disable Edge uplink. Check for NO-CARRIER on Leaf and loss of the neighbor. Restore uplink and verify the original pair.
5. Change Edge to rx-only. After the hold time Leaf loses Edge while ping and reverse discovery still work. Restore rx-and-tx and query Leaf again.

If discovery is empty, check `leaf lldpcli show interfaces` and `edge lldpcli show interfaces` after sourcing the helpers. Check carrier and the interface patterns before changing timers. Compare inbound captures with statistics. If a device was recreated, rebuild the lab to recreate its veth endpoint.

Run `sudo bash cleanup.sh` here after an interrupted manual run. It checks the ownership label on the two named devices and network. The base image is retained. Do not use the lab addresses, short timers or disclosure policy as production defaults.
