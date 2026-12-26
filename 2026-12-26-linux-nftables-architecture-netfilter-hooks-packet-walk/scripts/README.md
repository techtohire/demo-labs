# Linux `nftables` Deep Dive Practice Lab

Runnable production `nftables` rulesets, anti-lockout rollback playbook, and a self-tested Netfilter hook packet-walk simulator from the **Network Technician** deep dive on **How Linux `nftables` Actually Works**.

## Contents
- `nftables/router-firewall.nft` — Full stateful Linux router firewall using unified `inet` (IPv4 + IPv6), O(1) `@mgmt_ssh` & dynamic `@blocked_ips` sets, `vmap` zone dispatch, DNAT (`priority dstnat` / `-100`), and SNAT `masquerade` (`priority srcnat` / `+100`).
- `nftables/host-server-minimal.nft` — Clean starter ruleset for a standalone Linux web/SSH host.
- `nft_ruleset_verifier.py` — Audits both `.nft` files for lockout/reload mistakes and simulates 4 real packet walks through Netfilter hooks (`--self-test`).
- `triage-nftables.sh` — Runs the offline verifier and prints the 4-layer live Linux CLI & `nft monitor trace` triage playbook.

## Quick Local Practice (Zero Risk — Doesn't Touch Host Firewall)
```bash
chmod +x triage-nftables.sh
./triage-nftables.sh
```

## On a Lab Linux VM (Dry-Run First!)
```bash
sudo nft -c -f nftables/router-firewall.nft
```
