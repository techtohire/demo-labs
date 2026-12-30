# TACACS+ device administration lab

This lab uses the real **Cisco IOSv 15.9.3-M12 (CML)** router and **Cisco IOSvL2 2020 (CML)** switch in GNS3 2.2.63. The TACACS+ server and admin workstation are **CML Alpine 3.23.3 Host** end hosts. The server runs the Alpine `tacacs+ng` package as an OpenRC service. There is no web UI for the TACACS+ daemon; its config and logs are managed from the command line.

See [topology.svg](topology.svg) for the links and addresses, and the `r1.cfg.example`, `sw1.cfg.example`, and `tac_plus-ng.cfg.example` files for secret-free configuration examples. All links are in management VLAN 10, `10.49.0.0/24`. R1 uses `Gi0/0`, SW1 uses `Gi0/0` toward R1, `Gi0/1` toward the server, and `Gi0/2` toward the workstation. Server and workstation use `eth0`.

The server config lives at `/etc/tac_plus-ng.cfg`; authentication, authorization, and accounting logs live under `/var/log/tac_plus/`. Start it with `rc-service tac_plus-ng start`. Set `/var/log/tac_plus/` ownership to `tacacs:tacacs` before starting. The GNS3 project runs on the Linux GNS3 server; device management is through direct telnet consoles and SSH from the workstation.

The device method list checks the TACACS+ server group first and then the local emergency account for login and exec or command authorization. Accounting sends exec and privilege 15 command start and stop records to TACACS+. The operator profile permits `show` and denies configuration commands. Use a unique shared key and unique passwords at deployment time. Type them at the actual prompts or configure them without exposing their values on screen. No credentials are included in this folder.

## Verification sequence

1. Confirm `show ip interface brief`, `show ip ssh`, `show aaa servers`, and server reachability from both Cisco nodes.
2. SSH from ADMIN as `netadmin` to each device. Confirm privilege 15 and a permitted configuration command.
3. SSH as `operator`. Confirm `show privilege` works and `configure terminal` reports `Command authorization failed.`
4. Inspect `/var/log/tac_plus/auth.log`, `authorization.log`, and `accounting.log` on the server.
5. Stop `tac_plus-ng`; SSH as the local `breakglass` user to prove local fallback. Restart the daemon and retest TACACS+ login.

This lab uses TCP 49 internally. The temporary NAT used only to install `tacacs+ng` was removed before the live demo.
